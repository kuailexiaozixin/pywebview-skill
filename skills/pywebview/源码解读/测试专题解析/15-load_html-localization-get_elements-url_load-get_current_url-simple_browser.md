# 测试专题解析 · 15 导航与本地化测试

## 1. 涉及测试文件

| 测试文件 | 行数 | 核心验证点 |
|---|---|---|
| `tests/test_load_html.py` | 12 | `load_html` 方法：`window.load_html('...')`，子窗口内容更新，`events.loaded.wait()` 确保加载完成 |
| `tests/test_localization.py` | 25 | `localization` 参数：`window` 创建时传入 `localization` 字典，`run_test` 启动 `webview.start()`，页面加载后语言翻译正确 |
| `tests/get_elements.py` | 59 | `window.dom.get_elements()`：`#heading` 与 `.content` 选择器，`len(elements) == 1` / `2`，`node['innerHTML']` 读取，`NotImplementedError` 捕获 |
| `tests/test_url_load.py` | 12 | `load_url` 方法：`window.load_url('https://pywebview.flowrl.com')`，`events.loaded.wait()`，页面内容更新 |
| `tests/test_get_current_url.py` | 21 | `get_current_url` 方法：`window.get_current_url()` 返回当前 URL，`no_url` 为 `None`，`load_url` 后 URL 更新 |
| `tests/test_simple_browser.py` | 8 | `test_simple_browser`：`window = webview.create_window('Simple browser test', 'https://www.example.org')`，`run_test` 启动 GUI，页面加载完成 |

> 对应源码位置：`pywebview/webview/window.py`（`load_html`、`load_url`、`get_current_url`、`load_html`、`load` 事件）、`pywebview/webview/util.py`（`run_test`、`get_current_url` 等）。

---

## 2. `test_load_html.py`

### 2.1 `load_html` 函数体

```python
def load_html(window):
    window.load_html('<h1>This is dynamically loaded HTML</h1>')
```

- **实现**：`window.load_html()` 调用底层 `load_html` 方法，将 HTML 内容注入当前窗口，触发 `loaded` 事件。
- **验证点**：`run_test` 启动 `webview.start()`，主线程 `window.events.loaded.wait()` 等待页面加载完成，然后断言子窗口内容更新。

---

## 3. `test_localization.py`

### 3.1 `test_localization`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `window = webview.create_window('Localization test', 'https://www.example.org')` |
| 传递 `localization` 参数 | `run_test(webview, window, start_args={'localization': localization})` |
| 页面加载完成 | `window.events.loaded.wait(10)` |
| 语言翻译验证 | 页面内容应包含 `cocoa.menu.about` 等键对应的中文/英文翻译（如 `О программе`、`Services` 等） |

**源码对应**：`webview/webview/window.py` 的 `load` 方法与 `loaded` 事件；`webview/webview/util.py` 的 `run_test`。

---

## 4. `tests/get_elements.py`

### 4.1 `single` 与 `multiple` 测试

| 方法 | 实现 |
|---|---|
| `single_test` | `window.dom.get_elements('#heading')` → 断言 `len(elements) == 1`；`elements[0].node['innerHTML'] == 'Heading'` |
| `multiple_test` | `window.dom.get_elements('.content')` → 断言 `len(elements) == 2`；`elements[0].node['innerHTML'] == 'Content 1'`；`elements[1].node['innerHTML'] == 'Content 2'` |

---

## 5. `tests/test_url_load.py`

### 5.1 `url_load` 函数体

```python
def url_load(window):
    window.load_url('https://pywebview.flowrl.com')
```

- **实现**：`window.load_url()` 启动导航，页面加载后触发 `loaded` 事件，`window.events.loaded.wait()` 确保页面加载完成。
- **验证点**：页面内容应更新为 `pywebview.flowrl.com` 的内容。

---

## 6. `tests/test_get_current_url.py`

### 6.1 `current_url_test`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `window = webview.create_window('Get Current URL test', 'https://example.org')` |
| 读取 URL | `assert window.get_current_url() == 'https://example.org/'` |

### 6.2 `no_url_test`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `window = webview.create_window('Get Current URL test')`（无 URL） |
| 读取 URL | `assert window.get_current_url() is None` |

---

## 7. `tests/test_simple_browser.py`

### 7.1 `test_simple_browser`

```python
def test_simple_browser():
    window = webview.create_window('Simple browser test', 'https://www.example.org')
    run_test(webview, window)
```

- **实现**：`run_test` 启动 `webview.start()`，页面加载完成后结束测试。

---

## 8. 依赖关系图

```
load_html / load_url / get_current_url / simple_browser
        │
        └─> webview.start()  ←→  webview.create_window()  ←→  window.load_html / window.load_url / window.get_current_url
```

---

## 9. 排错锚点

| 现象 | 排错方向 |
|---|---|
| `load_html` 未生效 | 确认 `window.load_html()` 后 `window.events.loaded.wait()` 是否成功；页面内容是否更新 |
| `load_url` 未导航 | 检查 `window.load_url()` 是否传入有效 URL；`loaded` 事件是否触发 |
| `get_current_url` 为 `None` | 确认窗口已创建且未被 `destroy()`，`get_current_url` 仅返回非空 URL |
| `simple_browser` 页面未加载 | 检查 `run_test` 是否调用 `window.events.loaded.wait()`，页面内容是否显示 |

---

## 10. 相关专题引用

- [05-evaluate_js与run_js测试.md](05-evaluate_js与run_js测试.md)
- [07-dom操作测试.md](07-dom操作测试.md)
- [10-事件生命周期与死锁测试.md](10-事件生命周期与死锁测试.md)
- [00-测试体系总览.md](00-测试体系总览.md)