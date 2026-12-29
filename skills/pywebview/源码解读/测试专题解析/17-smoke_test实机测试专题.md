# 测试专题解析 · 17 smoke_test —— 实机/实窗口端到端测试

> 被测：[pywebview/tests/smoke_test/main.py](../../pywebview/tests/smoke_test/main.py)（800 行，Bottle 本地服务器 + 汇总 API）与 [pywebview/tests/smoke_test/tests/*.js](../../pywebview/tests/smoke_test/tests/)（mocha 前端套件）。
> 配套：[index.html](../../pywebview/tests/smoke_test/index.html)、[index.js](../../pywebview/tests/smoke_test/index.js)、[buildozer.spec](../../pywebview/tests/smoke_test/buildozer.spec)、[manifest.xml](../../pywebview/tests/smoke_test/manifest.xml)。
>
> 与 [00-测试体系总览.md](00-测试体系总览.md) 的定位：smoke_test 是「实机验收层」——开真窗口、起真 HTTP 服务器、前端 mocha 用例驱动 Python 桥接 API，断言回传到 Python 侧并打印报告。它不被 pytest 收集，由 `main.py` 直接 `webview.start()` 运行（实测环境下执行），与 `tests/test_*.py` 纯单元/模拟窗口测试互补，不重复。

## 0. 整体架构

```
前端 (mocha + chai, index.html/index.js)
   └─ 调用 window.pywebview.api.* （桥接 → Python 窗口方法）
Python 侧 API（main.py: 65-92 TestAPI, 239-461 WindowAPI, 463-532 DomAPI,
           538-606 NetworkAPI, 608-672 DataAPI, 693-749 Api）
   └─ window.* / webview.* / 真后端（winforms/winui3/gtk/qt/cocoa/android）
   └─ Bottle 本地服务器（/、/smoke/<name>、/cached、/<filename:path>）
   └─ Api.report 打印汇总：passed / failed / failures
```

`main.py:770-799` 为主入口，创建窗口并挂载全部 API，`webview.start(private_mode=False, menu=menu)`——**私有模式关闭**，用于实测环境；Android 对应 buildozer.spec，同时备注 python-for-android cryptography 配方当前 dlopen 失败，故本地服务器不启 HTTPS。

## 1. 核心辅助（main.py:94-125）

| 函数 | 行 | 作用 |
|---|---|---|
| `wait_for(event, name, trigger, timeout)` | 94-110 | 订阅一个窗口事件，执行 trigger()，等待事件在 timeout 秒内触发，返回事件参数；超时抛 `TimeoutError`；`finally` 中解除订阅（防泄漏） |
| `evaluate_promise(window, script, timeout)` | 113-125 | `window.evaluate_js(script, callback)` 带回调，等待 Promise 解析并返回值；实现「前端脚本 → Python 回调 → 阻塞等待」的双向通道 |

`OPTIONS_HTML`（128-135 行）、`OPTIONS_PROBE`（137-140 行）、`INSPECTION_HTML`（143-228 行）：供 `WindowAPI.open_with`/`open_for_inspection` 使用的内联页面（无边框拖拽区域、transparent/vibrancy 见面板、弹窗式用户手动检查页）。

## 2. `Api`（693-749 行）——前端与 Python 的对接入口

| 方法 | 行 | 供哪些前端用例调用 | 验证口径 |
|---|---|---|---|
| `eval(code)` | 694-696 | `tests/test-js-api.js` 等 | `eval(code)` 在本模块上下文执行 Python 代码，错误向前端冒泡 |
| `get_size()` | 698-699 | test-window | `[width, height]`，两元均 >0 |
| `get_window_info()` | 701-715 | test-window | `title/width/height/x/y/fullscreen/on_top/screens[].{width,height,x,y}` |
| `evaluate_js(code)` | 717-719 | test-window | 前端脚本求值返回 Python |
| `run_js(code)` | 721-723 | test-window | 无回调版求值 |
| `get_cookies()` | 724-727 | test-clear-data | `[cookie.output() ...]` |
| `clear_cookies()` | 729-730 | test-clear-data | `window.clear_cookies()` |
| `report(passed, failed, failures)` | 732-736 | mocha `after` | 终端打印 `pywebview smoke test (<renderer>): N passed, M failed` |
| `asyncSleep(ms)` | 738-740 | 前端异步等待 | `await asyncio.sleep(ms/1000)`，驱动前端 await 时序 |

## 3. `TestAPI`（65-92 行）——供前端 mocha 调用的暴露函数池

| 方法 | 行 | 返回 | 验证点 |
|---|---|---|---|
| `getRandomNumber` | 66-67 | `random.randint(0,100)` | 非固定值，断言只检查范围 |
| `sayHelloTo(name)` | 69-70 | `{'message': f'Hello {name}!'}` | 字符串拼接到 dict |
| `error()` | 72-73 | 抛 `Exception('This is a Python exception')` | 前端断言 `JavascriptException` 可捕获 |
| `getInteger/getString/getFloat/getList/getNone/getDict` | 75-91 | 420 / 字符串 / 4.20 / [1..5] / None / {..} | 各类型跨桥往返无损 |

## 4. `WindowAPI`（239-461 行）——窗口操作与几何（实窗口验证）

`_window` 类属性，所有方法作用于真实窗口实例：

| 方法 | 行 | 关键断言/等待 |
|---|---|---|
| `info()` | 244-250 | `{'renderer','token','screens':len,'windows':len}`——平台渲染器标识 |
| `set_title(title)` | 252-257 | 读写交换还原，返回新标题 |
| `resize(width,height)` | 259-265 | **若目标与当前差<20px，先错开 +100**避免“无 resized 事件”；`wait_for(events.resized,...)`，返回 `{event, size=[w.width,w.height], target=[width,height]}` |
| `move(x,y)` | 267-287 | GTK 每 configure 都 fire moved，故预轮询 20 次等位置落地；移动前后都还原原位，确保后续用例可触发 moved |
| `minimize_restore()` | 289-293 | `wait_for(events.minimized, w.minimize)` → `wait_for(events.restored, w.restore)` |
| `maximize_restore()` | 295-301 | 最大化/还原，返回前/后尺寸 |
| `toggle_fullscreen()` | 303-311 | 前后各 `time.sleep(1.5)`（**macOS 动画过渡**） |
| `on_top()` | 313-318 | 设 True 再 False，返回 `[enabled, w.on_top]` |
| `hide_show()` | 320-324 | `hide()` → `time.sleep(0.5)` → `show()` |
| `open_with(options, action)` | 329-365 | **动态 create_window**（内联 OPTIONS_HTML），`events.loaded.wait(10)`，评估后 `destroy()` 并等 `closed`（5 s） |
| `open_for_inspection(options)` | 367-379 | 创建窗口**不销毁**，供人工肉眼检查（transparent/vibrancy/shadow 等视觉项） |
| `get_current_url()` | 381-382 | 委托窗口 |
| `load_css()` | 384-385 | `:root { --pywebview-css-probe: 42; }` |
| `evaluate_js_promise()` | 387-391 | `evaluate_promise(...)` 获取 `resolve(42)` |
| `evaluate_js_exception()` | 393-398 | `throw new TypeError(...)` 向前端返回 `str(JavascriptException)`；无异常返回 None |
| `python_state(key,value)` | 400-404 | Python 写 state → `time.sleep(0.2)` → 前端 `window.pywebview.state[key]` 回读，验证跨语言状态同步 |
| `second_window()` | 406-446 | 创建第二窗口（TestAPI js_api）→ 标题/整数 API/窗口计数 → `load_html` 重载 → `second.destroy()` → 等 `closed`；finally 中若未关闭则强制 destroy（无残窗） |
| `confirmation_dialog()` | 448-449 | `window.create_confirmation_dialog(...)` |
| `file_dialog(dialog_type)` | 451-460 | OPEN/FOLDER/SAVE，`allow_multiple` 仅 open 为 True，`save_filename='smoke.txt'`；返回列表或 None |

## 5. `DomAPI`（463-532 行）——DOM 操作实测

全部在 `#dom-sandbox` 沙箱内操作，避免污染主页面：

| 方法 | 行 | 验证内容 |
|---|---|---|
| `create_and_query()` | 468-486 | `dom.create_element('<ul id="dom-list"></ul>', sandbox)` → `get_elements('.dom-item')` → `count/children/tag/text/parent/next/previous`，逐一回传 Python |
| `manipulate()` | 488-514 | 创建元素 → text/classes/style/attributes → hide/show（`element.visible` 断言） → `copy(id='dom-copy')` → 前端评估 `document.getElementById('dom-target')` 的 textContent/classList/color/data-smoke/copy 存在性 → `remove()` |
| `events()` | 516-531 | `button.events.click += on_click`；`window.run_js('document.getElementById("dom-button").click()')`；`clicked.wait(5)` 断言点击触发；事后 `button.events.click -= on_click` + `button.remove()` |

## 6. `NetworkAPI`（538-606 行）——本地服务器流量与请求/响应事件

`support()` 按渲染器分级（main.py:541-563）：

- `request` / `response`：`qtwebkit` 不支持；`qtwebengine` 响应需 Qt ≥ 6.6；
- `subresource_request`：除 wkwebview 外均支持；
- `subresource_response`：需响应支持、非 android、非 qtwebengine；
- `headers`：支持请求头且非 android；
- `subresource_headers`：`every_request` 且非 android；
- `subresource_cancel` / `navigation_cancel`：`every_request` / `requests` 且非 android。

`wait_for_response(path, timeout)`：轮询 `network['responses']`，匹配 `urlparse(response['url']).path`。

`cancel_navigation()`（578-605）：第二窗口 `events.request_sent += on_request` 返回 `False` 取消导航；`load_url('/smoke/blocked-navigation')` 后睡 2 s；返回服务器见到的该 URL 次数（应为 1 次且不触发响应）。

## 7. `DataAPI`（608-672 行）——`webview.clear_data()` 实测

- `cookies()`：在当前页写 `document.cookie='clearDataCookie=1; path=/'` + `localStorage.setItem('clearData','kept')`；`webview.clear_data(WebsiteData.COOKIES)`；断言 `cookies` 为空、`document_cookie` 为空、`storage` 仍为 `'kept'`（仅清 cookie）。
- `storage()`：Qt 与 Android 无法打开新窗口检查，故 `this.skip()`；新窗口读 `localStorage.getItem('clearData')` 为 null（STORAGE 清除）。
- `cache()`：`read_cached` 同步 XHR 读 `/cached`；服务器 `cached['version'] += 1`；**清缓存前同一窗口仍读旧版**（浏览器缓存生效）；`clear_data(CACHE)` 后新窗口读新版（`after_clear ≠ first`）。
  > 各方法最后由 `Api.report` 汇总；`test-clear-data.js` 显式标注「最后运行」，因为清 cookie/storage 会影响其他套件，Qt 清缓存后页面需重载才能继续加载。

## 8. 主模块级流（675-799 行）

- `on_request`（675-684）：记录 `request_sent` 事件；非本地主机不进入 `network['requests']`；访问 `/smoke/blocked` 返回 `False` 取消请求；请求头注入 `X-Smoke: smoke`。
- `on_response`（687-690）：记录 `response_received`；仅本地主机入 `network['responses']`。
- `__main__`（770-799）：Bottle app 作为窗口内容（`webview.create_window('pywebview', app, js_api=api, text_select=True)`），`create_state(window.state)` 预置 state；挂全部事件（`loaded/before_load/before_show/shown/request_sent/response_received`）；`window.expose(exposed_function)`；菜单「Re-run tests」执行 `location.reload()`；`webview.start(private_mode=False, menu=menu)`。

## 9. 前端 mocha 套件（tests/*.js）

| 文件 | 行 | 套件名 | 核心断言 |
|---|---|---|---|
| `test-window.js` | 178 | Window tests | `get_size` 返回长度为 2 的数字数组且 >0；`evaluate_js` 运行含函数/注释的脚本并返回混合类型数组（undefined/1/'two'/3.00001/{four:true}） |
| `test-dom.js` | 38 | DOM tests | `window.pywebview.api.dom.*` 驱动 DomAPI |
| `test-events.js` | 138 | Events tests | 窗口事件（loaded/shown/...）触发与 Python 侧监听 |
| `test-js-api.js` | 136 | JS API tests | `eval`、`getInteger` 等 TestAPI 的桥接调用 |
| `test-state.js` | 315 | State tests | `window.pywebview.state.*` 读写与 Python `python_state` 联动 |
| `test-window-functions.js` | 205 | Window functions tests | resize/move/minimize/fullscreen/on_top/hide-show/title 等 WindowAPI |
| `test-clear-data.js` | 33 | Clear data tests | `api.data.cookies/storage/cache`，标注「最后运行」 |

前端统一用 `window.pywebview.api.*` 发起桥接调用，用 `expect(...)`（chai）断言返回值，由 `Api.report` 回传结果到终端。

## 10. 与 pytest 单元测试（tests/test_*.py）的分工

| 维度 | pytest 单元测试（tests/test_*.py） | smoke_test（实机） |
|---|---|---|
| 是否启 GUI | 否（Mock/SimpleNamespace） | 是（真窗口） |
| 是否启服务器 | 否 | 是（Bottle，/smoke/...） |
| 跨语言断言 | Python 侧直接断言 util 函数 | 前端 JS → Python API → 断言 → 汇总 |
| 平台依赖 | 跨平台可 CI 运行 | 需实机/虚机，按 renderer 跳过部分用例 |
| 对应专题 | 16-test_util.py 等 | 本篇 |

## 11. 排错锚点

| 症状 | 先看哪段 | 对应实现 |
|---|---|---|
| `resize` 不触发 resized 事件 | §4 | 目标与当前差<20px 预错开 |
| GTK `move` 事件抖动 | §4 | 20 次位置轮询 |
| macOS fullscreen 尺寸取空 | §4 | 前后各 1.5 s 动画等待 |
| 响应头/请求头缺失 | §6 | 按 renderer 的 `support()` 分级 |
| Qt 无法验证 storage 清除 | §7 | `this.skip()`（无法打开第二窗口） |
| 页面缓存导致后端改版不可见 | §7 | 新窗口 probe（`_evaluate_in_new_window`） |
| 无窗口残留 | §4 second_window 的 finally 守护 | `if not closed.is_set(): second.destroy()` |
| 前端用例执行顺序影响结果 | §9 | test-clear-data 最后运行 |

## 12. 与相邻专题边界

- 桥接令牌与来源安全机制 → [../API专题解析/06-safety三重令牌与来源校验.md](../API专题解析/06-safety三重令牌与来源校验.md)；
- `State`/`Event` 单元级断言 → [16](16-test_util.py_辅助函数测试专题.md)、[10](10-事件生命周期与死锁测试.md)；
- `load_url` 服务器复用单元测试 → [12-http_server与请求响应测试](12-http_server与请求响应测试.md)。
