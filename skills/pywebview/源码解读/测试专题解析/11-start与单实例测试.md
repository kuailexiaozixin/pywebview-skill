# 测试专题解析 · 11 webview.start() 与单实例锁测试

## 1. 涉及测试文件

| 测试文件 | 行数 | 核心验证点 |
|---|---|---|
| `tests/test_start.py` | 61 | `webview.start()` 参数、`js_api` 调用、`func` 参数传递、`initialized` 返回 `False` 取消窗口 |
| `tests/test_single_instance.py` | 129 | 命名管道/Unix socket 单实例锁、stale socket 清理、第二次启动转发 `started` 事件与 launch 参数 |

> 对应源码位置：`pywebview/webview/` 下的 `window.py`（`evaluate_js`、`run_js`、`js_api` 注入）、`event.py`（`initialized`、`started`、`load` 事件）、`instance.py`（`claim()`、`_socket_dir()`、`_key()`、`_lock_path()`）。

---

## 2. `test_start.py`

### 2.1 `test_start`

| 行为 | 实现 |
|---|---|
| 创建窗口加载本地资产 | `webview.create_window('Relative URL test', 'assets/test.html', js_api=Api())` |
| `js_api` 对象 | `class Api: def test(self): return 'JS Api is working too'`，供 JS 侧 `window.pywebview.api.test()` 调用 |
| `assert_func` | `window.events.loaded.wait()` → `evaluate_js('document.getElementById("heading").innerText') == 'Hello there!'` → 背景色 `rgb(255, 0, 0)` → `window.testResult == 80085` → `assert_js(window, 'test', 'JS Api is working too')` |

**源码对应**：`window.py` 的 `evaluate_js`（eval + Promise + 异常捕获 + stringify）、`js_api` 注入机制（pywebview API 专题 05）；`assert_js` 封装在 `tests/util.py` 中，用于断言 JS 侧异步调用结果。

### 2.2 `test_start_func_args`

| 参数 | 预期 `received` |
|---|---|
| `args=None` | `()` |
| `args=5` | `(5,)` |

**机制**：`start_args={'func': lambda *params: received.put(params)}`，`func` 在 `webview.start()` 时被调用，参数原样转发。通过 `Queue` 跨线程取值，`timeout=5`。

### 2.3 `test_start_returns_when_initialized_cancels_the_window`

| 行为 | 实现 |
|---|---|
| 订阅 `initialized` | `window.events.initialized += initialized`，handler 接收 `renderer`，`return False` |
| 期望结果 | `renderers.get(timeout=1) == webview.renderer`；`window.native is None`；`window.events.shown.is_set()` 为 `False` |

**结论**：`initialized` handler 返回 `False` 会取消窗口创建，`webview.start()` 立即返回，窗口不显示，`native` 为 `None`。

---

## 3. `test_single_instance.py`

### 3.1 `test_stale_socket`（非 Windows）

| 行为 | 实现 |
|---|---|
| 模拟崩溃残留 | 在 `instance._socket_dir()` 下绑定并关闭一个 `AF_UNIX` socket，留下 `.sock` 与 lock 文件 |
| 启动 `CLAIM` 脚本 | `instance.claim()` 必须成功；`instance._listener is not None` |
| 清理断言 | 实例退出后，`.sock` 与 `_lock_path(key)` 均不存在 |

**源码对应**：`instance.py` 的 `_socket_dir()`、`_key()`、`_lock_path()`、`claim()`；单实例锁由命名管道（Windows）或 Unix socket（非 Windows）实现，崩溃残留的 socket 会被新实例覆盖/清理。

### 3.2 `test_second_launch`

| 行为 | 实现 |
|---|---|
| 首次启动 | `single_instance=True`，订阅 `started` 事件记录 `launch` |
| 第二个进程 | `webview.has_running_instance()` 返回 `True`，第二个进程不自建窗口，而是把命令行转发给首个实例 |
| 手动触发两次启动 | `launch(app, cwd)` 和 `launch(app, cwd, 'document.txt', '--option')` |
| 期望 `received` | ` [([], cwd), ([], cwd), (['document.txt', '--option'], cwd)]`，按到达顺序处理 |

**子进程执行**：`run(app, cwd, script, *args)` 用 `subprocess.run([sys.executable, '-c', script, ...], cwd=cwd, env={PYTHONPATH: ROOT, PYWEBVIEW_APP: app})`，`timeout=30`，断言返回码为 0。

**`LAUNCH` / `CHECK` / `CLAIM` 三段脚本**：
- `APP`：把 `sys.argv[0]` 设为环境变量 `PYWEBVIEW_APP`（各脚本路径独立）；
- `LAUNCH`：创建窗口并 `webview.start(single_instance=True)`（模拟第二个实例启动，会被首个实例拦截）；
- `CHECK`：打印 `webview.has_running_instance()`；
- `CLAIM`：调用 `instance.claim()` 并断言 `_listener is not None`。

---

## 4. 排错锚点

| 现象 | 排错方向 |
|---|---|
| `started` 事件收不到后续启动 | 单实例锁需正常工作；子进程环境需 `PYTHONPATH=ROOT`、`PYWEBVIEW_APP=app` |
| `initialized` handler 未取消窗口 | 确认 handler 返回 `False`（即取消）；窗口 `native` 应为 `None` |
| `evaluate_js` 返回非预期值 | 检查页面是否已 `loaded.wait()`；JS 侧 `window.testResult` 需在资产页中设置 |
| stale socket 未被清理 | 检查 `claim()` 是否成功移除 `_socket_dir()` 下的 `.sock` 与 `_lock_path(key)` |

---

## 5. 相关专题引用

- [事件、生命周期与死锁测试](10-事件生命周期与死锁测试.md)
- [JS API 桥接测试](01-js_api桥接测试.md) · [expose 与 token 测试](02-expose与token测试.md)
- [测试体系总览](00-测试体系总览.md)
