# 测试专题解析 · 13 多窗口与跨窗口 JS 桥测试

## 1. 涉及测试文件

| 测试文件 | 行数 | 核心验证点 |
|---|---|---|
| `tests/test_multi_window.py` | 118 | 多窗口下的 `js_api` 隔离（各窗口各自独立的 `Api1` / `Api2`）、`evaluate_js` 在多窗口间互不干扰、`load_html` / `load_url` 在子窗口上的行为、子窗口 `uid != 'MainWindow'` |

> 对应源码位置：`pywebview/webview/__init__.py`（`create_window` 的 `uid` 生成）、`pywebview/webview/window.py`（`js_api` 每窗独立注入）、`pywebview/webview/util.py`（`inject_pywebview` 按窗口枚举 `_functions`）。

---

## 2. 测试基建

文件顶部 `from .util import assert_js, run_test`。主窗口经 `window` fixture 创建（`html` 含 `<h1>Master window</h1>`）；子窗口在每个测试函数体内用 `webview.create_window(...)` 再建一个，断言其 `uid != 'MainWindow'` 后销毁（`child_window.destroy()`）。

---

## 3. 逐测试解析（全部为真实源码）

### 3.1 `test_bg_color`

| 行为 | 实现 |
|---|---|
| 主窗口 | `webview.create_window('Main window', background_color='#0000FF')` |
| `bg_color` 函数体 | 创建子窗口 `webview.create_window('Window #2', html=..., background_color='#0000FF')`；断言 `child_window.uid != 'MainWindow'`；`child_window.events.loaded.wait()`；`child_window.destroy()` |

**验证点**：每个窗口可独立设置 `background_color`；子窗口加载与销毁不影响主窗口。

### 3.2 `test_load_html`

| 行为 | 实现 |
|---|---|
| 主窗口 | `window` fixture（html） |
| `load_html` 函数体 | `child_window = webview.create_window('Window #2', html='<body style="background: red;">...')`；`child_window.load_html('<body style="background: blue;"><h1>Secondary Window #2</h1></body>')`；`child_window.events.loaded.wait()`；`child_window.destroy()` |

**验证点**：`load_html` 动态替换子窗口内容，`loaded` 事件再次触发。

### 3.3 `test_load_url`

| 行为 | 实现 |
|---|---|
| 主窗口 | `window` fixture |
| `load_url` 函数体 | `child_window = webview.create_window('Window #2')`（无初始 URL）；`child_window.load_url('https://pywebview.flowrl.com')`；`child_window.events.loaded.wait()`；`child_window.destroy()` |

**验证点**：先建空窗口再 `load_url` 导航，`loaded` 事件在导航完成后触发。

### 3.4 `test_evaluate_js`

| 行为 | 实现 |
|---|---|
| 主窗口 | `window` fixture |
| `evaluate_js` 函数体 | 子窗口加载 `https://pywebview.flowrl.com`；主窗口执行 `document.body.style.backgroundColor = '#212121'` + `function test(){ return 2 + 5; } test();` → `result1 == 7`；子窗口执行 `2 + 2` 版本 → `result2 == 4`；`child_window.destroy()` |

**验证点**：`evaluate_js` 的脚本在**各自窗口的页面上下文**执行，互不串扰；脚本含注释（`// comment`）与函数定义也能正确返回求值结果。

### 3.5 `test_js_bridge`

| 行为 | 实现 |
|---|---|
| 主窗口 | `webview.create_window('Multi-window js bridge test', html=..., js_api=Api1())`，`Api1.test1()` 返回 `1` |
| `js_bridge` 函数体 | 子窗口 `webview.create_window('Window #2', html=..., js_api=Api2())`，`Api2.test2()` 返回 `2`；断言 `child_window.uid != 'MainWindow'`；`assert_js(window, 'test1', 1)`；`assert_js(child_window, 'test2', 2)`；`child_window.destroy()` |

**验证点**：**每个窗口的 `js_api` 完全独立**——主窗口页面只能调 `test1`，子窗口页面只能调 `test2`，即使两个窗口同时打开。

**源码对应**：`util.py` 的 `inject_pywebview` 按窗口枚举 `_functions`（API 专题 05）；`window.py` 的 `expose()`/`js_api` 注入与 `uid` 隔离。

---

## 4. 依赖关系图

```
webview.create_window('Main window', ...)     ← fixture，uid='MainWindow'
        │
        ├─ webview.create_window('Window #2', ...)  ← 子窗口，uid 由 uuid 生成
        │       ├─ js_api=Api2()  ← 各自独立的 _functions
        │       ├─ events.loaded.wait() ← 每次导航/加载后触发
        │       └─ child_window.destroy() ← 测试结束销毁子窗口
        │
        └─ run_test(webview, window, func, args)  ← webview.start() 阻塞主线程
```

---

## 5. 排错锚点

| 现象 | 排错方向 |
|---|---|
| 子窗口 `js_api` 调用串到主窗口 | 检查 `inject_pywebview` 是否按窗口注入各自的 `_functions`；`uid` 必须唯一（`'MainWindow'` 为主窗口保留名） |
| 子窗口 `loaded` 不触发 | `load_html`/`load_url` 会 `clear()` 再 `set()` `loaded` 事件，确认导航真正开始（URL 可达） |
| 子窗口销毁后主窗口异常 | `destroy()` 只销毁自身；最后剩一个窗口时 `fire_quitting` 才可能退出 |
| `evaluate_js` 串窗 | 脚本由各平台后端投递到该窗口的 WebView，检查后端的窗口句柄映射 |

---

## 6. 相关专题引用

- [JS 桥与 token 测试 → 01-js_api桥接测试.md、02-expose与token测试.md](01-js_api桥接测试.md)
- [start 与单实例 → 11-start与单实例测试.md](11-start与单实例测试.md)
- [事件、生命周期与死锁 → 10-事件生命周期与死锁测试.md](10-事件生命周期与死锁测试.md)
