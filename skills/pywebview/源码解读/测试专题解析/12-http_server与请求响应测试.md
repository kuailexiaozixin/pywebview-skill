# 测试专题解析 · 12 HTTP Server 与请求响应测试

## 1. 涉及测试文件

| 测试文件 | 行数 | 核心验证点 |
|---|---|---|
| `tests/test_http_server.py` | 93 | `BottleServer` 启动、路由匹配、Host 头校验、404 路径处理、SSL 证书生成、路径规则（`127.0.0.1` 与 `localhost` 正常，其他域名/子域名 403） |
| `tests/test_request.py` | 108 | `request_sent` 事件、请求头修改、取消请求、服务器响应（200/404）、POST 方法与 `body` 处理 |
| `tests/test_response.py` | 63 | `response_received` 事件、状态码 200、Content-Type 与 Content-Length、Qt 6.6+ 条件跳过 |
| `tests/test_cookies.py` | 144 | `get_cookies` / `clear_cookies` / `clear_data`：读取与清除 Cookie、清理 WebsiteData（`COOKIES` / `CACHE` / `STORAGE`，Qt 不支持 `STORAGE`） |
| `tests/test_download.py` | 71 | `ALLOW_DOWNLOADS` 设置与 `start_download` 按钮触发的下载验证（`verify_result()`） |

> 对应源码位置：`pywebview/webview/webview/http.py`（`BottleServer`）、`pywebview/webview/event.py`（`request_sent`、`response_received` 事件）。

---

## 2. `test_http_server.py`

### 2.1 `test_start`

| 行为 | 实现 |
|---|---|
| 创建窗口加载本地资产 | `webview.create_window('Relative URL test', 'assets/test.html', js_api=Api())` |
| `js_api` 对象 | `class Api: def test(self): return 'JS Api is working too'`，供 JS 侧 `window.pywebview.api.test()` 调用 |
| `assert_func` | `window.events.loaded.wait()` → `evaluate_js('document.getElementById("heading").innerText') == 'Hello there!'` → 背景色 `rgb(255, 0, 0)` → `window.testResult == 80085` → `assert_js(window, 'test', 'JS Api is working too')` |

**源码对应**：`webview/webview/window.py` 的 `evaluate_js`（eval + Promise + 异常捕获 + stringify）、`js_api` 注入机制（pywebview API 专题 05）；`assert_js` 封装在 `tests/util.py` 中，用于断言 JS 侧异步调用结果。

### 2.2 `test_ssl`

| 行为 | 实现 |
|---|---|
| 启动 SSL 服务器 | `webview.create_window('SSL test', 'assets/test.html', js_api=api)`，`start_args={'ssl': True}` |
| 后端证书 | `webview` 后端接受本地自签名证书（依赖 `cryptography`） |
| 断言 | `window.evaluate_js('window.location.protocol') == 'https:'`；`window.get_current_url().startswith('https://')`；`assert_func` 验证页面内容 |

**源码对应**：`webview/webview/window.py` 的 `load_url`（`https://` 与 `http://` 协议区分），`ssl` 参数处理逻辑在 `webview/webview/http.py`。

### 2.3 `test_host_header`

| 场景 | 阶段 | 动作 | 期望 |
|---|---|---|---|
| 页面本地请求 | `before_show` / `before_load` | `conn.putrequest('GET', '/test.html', skip_host=True)` | 200 |
| 正常域名 | 正常 | `conn.putheader('Host', host.format(port=server.port))` | 200 |
| 非正常域名 | 正常 | `conn.putheader('Host', host.format(port=server.port))`（如 `evil.example`） | 403 |
| 空 Host | 正常 | `conn.putheader('Host', '')` | 403 |
| 无效端口 | 正常 | `conn.putheader('Host', '127.0.0.1:1')` | 403 |
| 子域名 | 正常 | `conn.putheader('Host', '127.0.0.1.evil.example:{port}')` | 403 |
| 空 Host 字符串 | 正常 | `conn.putheader('Host', '')` | 403 |

**关键结论**：服务器根据 `Host` 头的值判断请求来源，不做 DNS 解析；`skip_host=True` 表示不携带 Host 头，服务器会使用默认 Host（`Host` 头缺失时使用 `Host` 头的默认值）。

### 2.4 `test_root_path`

| 行为 | 实现 |
|---|---|
| 请求根路径 | `conn.request('GET', '/')` |
| 期望结果 | 404（而非 500 或 502） |

**结论**：`BottleServer` 会将未匹配的路径视为 404，而非服务器错误。

---

## 3. `test_request.py`

### 3.1 `test_request_event`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Headers test', app, width=800, height=600)` |
| 订阅 `request_sent` | `headers_window.events.request_sent += on_request` |
| 事件处理 | `on_request(window, request)`：`request.method == 'GET'` 且 `'127.0.0.1'` 在 `request.url` 中 |
| 并发控制 | `lock = Lock()`，`lock.acquire()` → `run_test(webview, headers_window, request_test, (exceptions, lock))` |

### 3.2 `test_request_headers`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Headers test', app, width=800, height=600)` |
| 订阅 `request_sent` | `headers_window.events.request_sent += modify_request_headers` |
| 修改请求头 | `request.headers['Pywebview'] = 'test'` |

### 3.3 `test_request_cancel`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Cancel test', app)` |
| 订阅 `request_sent` | `window.events.request_sent += cancel_blocked` |
| 取消逻辑 | `if request.url.endswith('/blocked') or request.method == 'POST': cancelled.append(request.url); return False` |
| 期望结果 | `received` 列表应为 `['/blocked']`，且 `window.load_url` 后页面内容为 `'allowed'` |

---

## 4. `test_response.py`

### 4.1 `test_response_event`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Response test', app, width=800, height=600)` |
| 订阅 `response_received` | `window.events.response_received += on_response` |
| 事件处理 | `on_response(response)`：`if 'favicon' in response.url: return`；`assert response.status_code == 200`；`assert '127.0.0.1' in response.url`；`assert 'text/html' in response.headers['Content-Type']`；`assert response.headers['Content-Length'] == '4'`；`lock.acquire()` 保护异常 |
| 条件跳过 | `_qt_without_response_event()`：`PYWEBVIEW_GUI != 'qt'` 则跳过 |

**源码对应**：`pywebview/webview/event.py` 的 `response_received` 事件；`webview/webview/window.py` 的 `response_received` 调用。

---

## 5. `test_cookies.py`

### 5.1 `test_get_cookies`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Cookie test', 'assets/test.html')` |
| 读取 Cookie | `window.get_cookies()` → 断言 `len(cookies) == 1`；`output().startswith('Set-Cookie: pywebview=true; Domain=127.0.0.1;')`；`name == 'pywebview'`；`value == 'true'` |

### 5.2 `test_clear_cookies`

| 行为 | 实现 |
|---|---|
| 读取 Cookie | `len(window.get_cookies()) == 1` |
| 判断本地存储 | `window.evaluate_js('!!window.localStorage')` 为 `True` |
| 清除 Cookie | `window.clear_cookies()` |
| 断言 | `len(window.get_cookies()) == 0`；`window.evaluate_js('document.cookie') == ''`；若有本地存储则 `localStorage.getItem('pywebview') == 'kept'` |

### 5.3 `test_clear_data`

| 行为 | 实现 |
|---|---|
| 读取 `WebsiteData` | `len(window.get_cookies()) == 1` |
| 本地存储 | `window.evaluate_js('!!window.localStorage')` |
| 清除 Cookies | `webview.clear_data(WebsiteData.COOKIES)` |
| 清除 Cache | `webview.clear_data(WebsiteData.CACHE)` |
| 清除 Storage | `webview.clear_data(WebsiteData.STORAGE)`（Qt 不支持） |

---

## 6. `test_download.py`

### 6.1 `test_download`

| 行为 | 实现 |
|---|---|
| 创建窗口 | `webview.create_window('Download test', html=html)` |
| 启用下载 | `webview.settings['ALLOW_DOWNLOADS'] = True` |
| 触发下载 | `window.evaluate_js("document.getElementById('start_download').click();")` |
| 等待 | `time.sleep(0.5)` |
| 验证 | `window.dom.get_elements('#start_download')` 长度为 1；`window.evaluate_js('verify_result();')` 返回 `True` |

**源码对应**：`pywebview/webview/window.py` 的 `dom` 对象与 `pywebview/webview/window.py` 的 `settings` 设置。

---

## 7. 依赖关系图（本篇）

```
测试执行线
  run_test(webview, window, test_func, args)
        │
        ├─► 独立线程 webview.start() ──► 平台后端建窗、注入 js_api、生命周期事件
        │                                   │
        │                                   ├─► before_show / before_load / closing（blocking handler）
        │                                   ├─► loaded / shown
        │                                   └─► started（app 事件）
        │
        └─► 主线程 test_func(window, *args)
                  ├─► window.events.loaded.wait() 等待页面就绪
                  ├─► window.evaluate_js(...) / window.run_js(...)
                  └─► 断言
```

---

## 8. 排错锚点

| 现象 | 排错方向 |
|---|---|
| `test_http_server` 403 错误 | 检查 `Host` 头是否匹配；`127.0.0.1` 与 `localhost` 正常，其他域名/子域名 403 |
| `test_request_event` 断言失败 | 确认 `lock` 是否被 `acquire`，`request.method` 是否匹配 `'GET'`，`request.url` 中是否包含 `'127.0.0.1'` |
| `test_response_received` 事件未触发 | 检查 `window.events.response_received` 是否已绑定；Qt 6.6+ 条件是否排除了 |
| `test_get_cookies` 返回空 | 确认页面已加载（`window.events.loaded.wait()`）；确认 `localStorage` 是否被禁用 |

---

## 9. 相关专题引用

- [事件生命周期与死锁测试 → 10-事件生命周期与死锁测试.md](10-事件生命周期与死锁测试.md)
- [evaluate_js/run_js 测试 → 05-evaluate_js与run_js测试.md](05-evaluate_js与run_js测试.md)
- [State 共享状态测试 → 06-state共享状态测试.md](06-state共享状态测试.md)
- [窗口几何与视觉形态测试 → 08-窗口几何与形态测试.md、09-视觉形态与透明测试.md](08-窗口几何与形态测试.md) 与 [09](09-视觉形态与透明测试.md)