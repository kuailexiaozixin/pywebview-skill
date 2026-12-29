# 测试专题解析 · 18 Android 真机测试专题

> 被测：[`pywebview/tests/android/`](../../pywebview/tests/android/)（pytest Android 汇总）与
> [pywebview/tests/android/shared/](../../pywebview/tests/android/shared/)（已适配 Android 的 pytest 单元测试，由 `main.py` 入口 + `ci_check.sh` 脚本驱动）。
>
> 与 [00-测试体系总览.md](00-测试体系总览.md) 的定位：Android 测试是 smoke_test 与 pytest 单元测试的平台延伸——在真实 Android 环境（模拟器或实机）下启动多窗口、测试 Cookie/ClearData、窗口尺寸/URL 与 JNI 洪水风险。pytest 用 `PYWEBVIEW_TEST_RESULT::FAIL/PASS` 标记每个用例，CI (`ci_check.sh`) 通过 `adb logcat` 捕获结果并汇总。Android 套件不使用实测前端 JS，而是用 Python pytest 配合 symlinked `shared/` 文件，故本篇与 smoke_test（前端 mocha）互补。

## 0. 架构概览

```
Android CI 入口
├─ main.py                    # pytest runner + LogcatReporter（每用例结果打印 PYWEBVIEW_TEST_RESULT::...）
├─ ci_check.sh                # 构建+安装+启动+轮询 DONE/marker 直至超时，写 summary.md
├─ shared/                    # 适配后的 pytest test_*.py（symlinked 到 tests/ 中的同名文件）
│   ├─ test_cookies_android.py
│   ├─ test_request_android.py
│   └─ test_window_android.py
└─ Android app (pyjnius/JNI)  ← pywebview symlink
    └─ .../webview/           # Python 包装层，由 buildozer 注入 APK
```

### 0.1 流程图

```
buildozer android debug   (生成 bin/*.apk，Python + Kivy + WebView)
   │
   ▼
adb install -r bin/*.apk   (复用数据目录，故每次 pm clear)
   │
   ▼
adb logcat -c > logcat.txt
   │
   ▼
timeout 600s adb logcat -v threadtime > logcat.txt &   # threadtime 记录 pid/tid
   │
   ▼
adb shell am start -n com.pywebview.pywebviewpytest/org.kivy.android.PythonActivity
   │
   ▼
pytest ... shared/*.py  (pytest 在设备上运行，结果通过 logcat 打印 PYWEBVIEW_TEST_RESULT:: 标记)
   │
   ▼
ci_check.sh 轮询 logcat.txt 直至看到 PYWEBVIEW_TEST_RESULT::DONE::0::P::S
   │
   ▼
write_step_summary → 退码 0（全绿）/ 1（红/超时/未运行）
```

### 0.2 操作系统与版本

| 变量 | 默认值 | 说明 |
|---|---|---|
| `PYWEBVIEW_ANDROID_TEST_TIMEOUT` | `600` | 秒（20 分钟），`ci_check.sh` 超时退出 |
| `APP_ANDROID_ARCHS` | `x86_64` | buildozer 构建的 ABI |
| `PACKAGE` | `com.pywebview.pywebviewpytest` | 固定包名 |
| `ACTIVITY` | `org.kivy.android.PythonActivity` | Kivy/Android 入口 Activity |

## 1. `main.py`（pytest 结果汇总）

- `LogcatReporter`：`pytest_runtest_logstart` 启动 `TEST_TIMEOUT=60s` 看门狗线程；`pytest_runtest_logreport` 折叠 setup/call/teardown 为单行；`_message` 只保留关键报错而非完整长 repr（`[:1500]`）。
- 结果标记：`PYWEBVIEW_TEST_RESULT::FAIL::{nodeid}::{message}` / `PYWEBVIEW_TEST_RESULT::PASS::nodeid` / `PYWEBVIEW_TEST_RESULT::SKIP::nodeid` / `PYWEBVIEW_TEST_RESULT::DONE::{exitstatus}::{passed}::{failed}::{skipped}`。
- `_timed_out`：若某测试卡死 60s，`faulthandler.dump_traceback` 到 stdout，`os._exit(1)` 直接结束整个进程——这也是为何 `ci_check.sh` 必须轮询 `DONE`，因为可能在测试进行中被 watchdog 杀掉。

## 2. `shared/test_cookies_android.py`（Cookie 与 ClearData）

- `COOKIE_START_ARGS = {'private_mode': False}`：Android fixture 预先设置 `android._state['private_mode'] = False`（private mode 的关闭并非 `webview.start(private_mode=False)` 就足够，因为 backend 已重新导入导致 `_state` 重绑定）。
- `window` fixture：设置 `private_mode=False`、`webview.create_window('Cookie test', app)`（Bottle app，`/` 路由返回 `pywebview=true` 的 cookie），窗口销毁后重置 `android._state['private_mode'] = True`。
- **测试用例**（3 个）：
  - `test_get_cookies`：`window.get_cookies()` 返回长度为 1，且键 `'pywebview'` 的 Morsel `value == 'true'`（断言 Cookie 写入成功）。
  - `test_clear_cookies`：`window.clear_cookies()` 后 `len(window.get_cookies()) == 0`（清除成功）。
  - `test_clear_data`：三阶段递进：
    1. 先读当前 cookie 数量（应为 1）与 localStorage 是否存在 (`!!window.localStorage`)；
    2. `webview.clear_data(WebsiteData.COOKIES)`：cookie 清除但 `localStorage` 保留（`localStorage.getItem('pywebview') == 'kept'`）；
    3. `webview.clear_data(WebsiteData.CACHE)`：cache 清除后，再次读 localStorage 仍为 `'kept'`（证明 cookie/cache/sstorage 三者相对独立）；
    4. `webview.clear_data(WebsiteData.STORAGE)`：storage 清除后，新窗口 `load_url` 读 `localStorage.getItem('pywebview') is None`，证明彻底清除。

> **Android 特有**：在没有 `ssl=True`（无 cryptography）的环境下，HTTP 是明文授权。此外读写 localStorage 需确保页面已加载。

## 3. `shared/test_request_android.py`（请求事件）

- 窗口 fixture：只创建 `app = Bottle()` + `webview.create_window('Request test', app)`。
- 测试 `test_request_event`：
  - `window.events.request_sent += on_request` 订阅请求事件；
  - `lock.acquire()` + `run_test(webview, window, request_test, (exceptions, lock))`：`request_test` 首先 `lock.acquire(timeout=10)`（防止事件处理线程永久阻塞）；
  - `on_request` 中的 `try...finally` 中 `lock.release()`，保证即使测试抛出异常锁也会被释放；
  - 仅断言 `request.method == 'GET'` 且 `'127.0.0.1' in request.url`；其他（`response_received`、`header 修改`）需自定义 PyWebViewClient，在本 snapshot 中已**跳过**（见 README：「只覆盖 request_sent，request/reponse 需要自定义 PyWebViewClient，已跳过」）。

## 4. `shared/test_window_android.py`（窗口尺寸/URL 与 JNI 洪水风险）

- `HTML = '<html><body>window test</body></html>'`：一个最小 HTML，无额外资源。

- `test_window_size`：
  - Android window 大小即为 activity 大小，直接断言 `window.width > 0` 与 `window.height > 0`——不校具体像素（不同机型分辨率差异巨大）。

- `test_current_url`：
  - Android 默认用 `loadDataWithBaseURL` 配合 `null base URL`，WebView 报 `about:blank`；
  - `get_current_url()` 必须返回 `'127.0.0.1' in url` 的 URL，这意味着服务器必须能通过 `127.0.0.1` 访问，且窗口已成功加载本地服务器页面。

> **JNI 洪水风险**：README 指出此套件创建/销毁约 50 个窗口。若每个窗口都分配全局 JNI 引用却未正确释放，会在运行 13%–86% 时出现 `JNI DETECTED ERROR IN APPLICATION: use of deleted global reference`。Rule：自行构造的 `PythonJavaClass` 必须**由我们自己保持存活**（`_retained_proxies`），而 pyjnius 转换的普通 callable 则**不**（它们会被添加到 `activeLambdaJavaProxies`，process-wide 生存期，需自行管理）。

## 5. `ci_check.sh`（CI 流水线脚本）

- `PACKAGE`/`ACTIVITY` 固定；
- `TIMEOUT_SECONDS=${PYWEBVIEW_ANDROID_TEST_TIMEOUT:-600}`（默认 10 分钟）；
- `adb install -r`（`-r` 保留数据目录，故每次必须 `adb shell pm clear "$PACKAGE"` 以获得干净状态）；
- `adb logcat -c` + `adb logcat -v threadtime > logcat.txt &`：`threadtime` 格式 `date pid tag tid`——关键字段 `tid` 用于区分 UI 线程与测试线程；
- `PYWEBVIEW_TEST_RESULT::$1`：`marker_lines()` 用 `sed` 抽取 `s/.*PYWEBVIEW_TEST_RESULT::$1:://p`，抽取 `FAIL/PASS/SKIP/DONE` 标记；
- `done_marker_present()`：grep `PYWEBVIEW_TEST_RESULT::DONE`；
- **退出码逻辑**：
  - `FAILED_COUNT > 0` → exit 1 + 写 summary 标注失败；
  - `EXIT_STATUS != 0`（pytest collection error） → exit 1；
  - `PASSED_COUNT == 0` → exit 1（拒绝报告“成功”且 0 测试）；
  - `SKIPPED_COUNT > 0` → exit 1（强制至少跑完）；
  - 全绿 → exit 0 + 写 summary 标注 `PASSED_COUNT passed`。

> **三大 Gotchas**（见 README:103-112）：
> 1. `android.no-byte-compile-python = True`：p4a `-OO` 只会产 `.pyc`，pytest 会收藏不到 test 文件且 `assert` 全部消失。
> 2. `android`/`pyjnius` 必须在 `requirements` 中声明；sdl2 bootstrap 不会自行拉取它们。
> 3. 无 `cryptography`，故无 `ssl=True`；cleartext HTTP 通过 `manifest_application.xml` 授权。

## 6. `README.md`（Android CI 运行手册）

- **Live/log/artifact 三种观测方式**：
  - **Live**（job log，`[device]` 前缀）pytest 输出 + `AndroidRuntime`；
  - **Run summary page**：pass/fail 计数、失败用例名单、app 输出；
  - **Artifact**（`android-logcat-<attempt>.txt`）未过滤完整 log，含 `chromium`、WebView internals、JNI 报错。
- **线程 ID**：`tid` 让人区分 UI 线程与 test 线程，便于追踪 JNI 问题。
- **Java-facing proxies must never be freed**（第 43-69 节）：pyjnius 构造 `PythonJavaClass` 通过「裸指针」递交 Java 全局引用；收集该对象会删除全局引用，令 Java 端持有悬垂指针。单窗口 app 通常不可见；此套件创建/销毁 ~50 个窗口，才是洪水可见的。
- **两分钟轮询**：建议至少跑 3 次同一变更前才判定绿色。
- **Calling same Java method from two threads at once**（第 71-98 节）：同一方法并发 bind/race：第二次 bind 可能释放第一次的 receiver，导致 `stale Global` 错误。Backend 用 `Activity.runOnUiThread` + `base.run_on_ui_thread` 锁 规避；`EventLoop.mainloop()` 改为 `Event Event` 代替 Choreographer frame callback。
- **Gotchas**（第 103-112 节，同上见 5）重申。

## 7. 与桌面 pytest 单元测试（tests/test_*.py）的分工

| 维度 | pytest 单元测试（tests/test_*.py） | Android pytest |
|---|---|---|
| 是否启 GUI | 否（Mock/SimpleNamespace） | 是（真实 Android WebView + Kivy Activity） |
| 是否启服务器 | 否 | 是（内嵌 Bottle，由 main.py 提供 /、/smoke/...） |
| 测试框架 | pytest 原生 + Mock | pytest + `PYWEBVIEW_TEST_RESULT::` logcat 标记 + LogcatReporter |
| 跨平台 CI | GitHub Actions `matrix`，在 macOS/Linux/Windows 虚拟机上运行 | `buildozer android debug` + `adb`，必须真设备/模拟器 |
| 对应专题 | 16-test_util.py、17-smoke_test 等 | 本篇 |

## 8. 排错锚点

| 症状 | 先看哪段 | 对应实现 |
|---|---|---|
| `JNI DETECTED ERROR` | README 第 43-83 节 | JNI 全局引用管理、`_retained_proxies` |
| pytest 卡死 60s 后退出 | main.py 第 52-71 节 | LogcatReporter watchdog |
| CI 超时退出 1 | ci_check.sh 第 131-186 节 | DONE marker 轮询 |
| Cookie 清除后 localStorage 仍残留 | shared/test_cookies_android.py 第 56-78 节 | CACHE/STORAGE 需要新窗口 probe |
| `about:blank` 无法获取 URL | shared/test_window_android.py 第 36-40 节 | `get_current_url()` 必须返回包含 127.0.0.1 的 URL |
| buildozer 找不到 APK | ci_check.sh 第 90-95 节 | `bin/*.apk` 不存在，需先 buildozer |
| assert 全部消失 | README 第 105-107 节 | `android.no-byte-compile-python = True` 与 requirements 声明 |

## 9. 与相邻专题边界

- pytest 单元测试的跨语言逻辑 → [16](16-test_util.py_辅助函数测试专题.md)；
- smoke_test 的前端驱动 → [17](17-smoke_test实机测试专题.md)；
- 令牌/来源安全机制 → [../API专题解析/06-safety三重令牌与来源校验.md](../API专题解析/06-safety三重令牌与来源校验.md)；
- `State`/`Event` 单元级断言 → [06](06-state共享状态测试.md)、[10](10-事件生命周期与死锁测试.md)。
