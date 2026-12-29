# 测试专题解析 · 16 test_util.py —— util 模块单元测试

> 被测对象：[pywebview/webview/util.py](../../pywebview/webview/util.py)（桥接分发、令牌校验、cookie 解析、JS 注入、后端选择等运行时支撑函数）。
> 测试文件：[pywebview/tests/test_util.py](../../pywebview/tests/test_util.py)（1350 行）。
>
> 与实机窗口类测试的根本区别：本文件**几乎全部为纯单元测试**——不起真实 GUI 窗口，用 `Mock`、`SimpleNamespace`、`monkeypatch` 伪造窗口与后端，直接调用 `util` 函数断言行为。它测的是「桥接与安全逻辑本身」，而 [02-expose与token测试](02-expose与token测试.md)、[03-js_api_origins来源校验测试](03-js_api_origins来源校验测试.md) 测的是「注入到真实窗口后端后的集成行为」。两者互补，不重复。

## 0. 文件级地图

| 测试类/函数 | 行号 | 被测函数 | 主题 |
|---|---|---|---|
| `test_injection_resource_failure_does_not_escape_native_callback` | 67-86 | `inject_pywebview` | 注入资源读取失败不逃逸到原生回调 |
| `test_injection_failure_releases_loaded` | 89-111 | `inject_pywebview` | 注入失败时释放 `loaded` 事件 |
| `test_invalid_js_template_identifies_the_resource` 等 3 个 | 122-149 | `load_js_files` | JS 文件缺失/模板占位符/glob 元字符目录 |
| `TestParseFileType` | 152-188 | `parse_file_type` | 文件对话框过滤器解析 |
| `TestCreateCookie` | 191-322 | `create_cookie` | Set-Cookie / cookie 字典双路解析 |
| `TestBridgeTokenValidation` | 325-370 | `js_bridge_call`、`is_js_bridge_token_valid` | 桥接令牌与会话令牌分离 |
| `TestJsBridgeHardening` | 373-899 | 桥接分发全套 | 方法白名单、来源校验、结果回传 |
| `TestLocalTlsCert` | 902-938 | `pem_to_der`、`is_local_tls_cert` 等 | ssl=True 本地证书信任 |
| `TestWindowApiCall` | 941-1016 | `_api_call` 装饰器群 | 窗口方法等待事件后才调后端 |
| `TestLoadUrlServer` | 1019-1073 | `load_url` | 服务器复用与目录越界 |
| `TestState` | 1076-1134 | `State` | 状态同步单元级断言 |
| `TestEvent` | 1137-1171 | `Event` | 事件系统单元级断言 |
| `TestGuilib` | 1174-1275 | `guilib.initialize` | 后端选择顺序与回退 |
| `TestHelpers` | 1278-1350 | `ImmutableDict`、`is_local_url` 等 | 杂项辅助函数 |

模块级开关（[test_util.py:29](../../pywebview/tests/test_util.py)）：

```python
pytestmark = pytest.mark.usefixtures('quiet_console_log')
```

被测代码大量走错误路径、故意打 traceback 日志，该 fixture 静默控制台输出避免噪音。

## 1. 测试脚手架：两个关键伪造工具

### 1.1 `_SyncThread`（34-39 行）+ `sync_threads` fixture（42-45 行）

```python
class _SyncThread:
    def __init__(self, target, args=(), **kwargs):
        self._target, self._args = target, args
    def start(self):
        self._target(*self._args)

@pytest.fixture
def sync_threads(monkeypatch):
    monkeypatch.setattr(util, 'Thread', _SyncThread)
```

把 `util` 里所有 `threading.Thread` 换成**同步立即执行**的替身。这样 `js_bridge_call` 分发结果到页面回调的线程也变成同步，测试就能用 `assert target.called` 直接判断「调用有没有发生」——否则异步线程会在断言之后才跑，产生假绿。

### 1.2 `_bridge_window`（48-57 行）+ `_send`（60-64 行）

```python
def _bridge_window(url=TRUSTED_URL, restricted=False, **kwargs):
    window = webview.create_window('Bridge', **kwargs)
    window._js_api_token = 'document-token'
    window._js_api_restricted = restricted
    window._js_api_document_url = url
    window._functions['target'] = Mock(return_value='ok')
    window.gui = Mock()  # receives the result of accepted calls
    window.events.before_load.set()
    return window
```

真实 `Window` 实例 + 手工伪造的注入态：预设文档令牌、受限标志、文档 URL，再 mock 掉 `gui`。`_send` 则直接调 `js_bridge_call(...)` 并返回 `Mock.called`——绕开真实 WebView，只测 Python 侧分发逻辑。

## 2. 注入失败路径（67-111 行）

`inject_pywebview` 在真实浏览器回调（原生线程）里执行，任何异常逃逸都会崩掉整个进程。三个用例锁定它必须「自我消化」：

| 用例 | 注入方式 | 断言口径 |
|---|---|---|
| `test_injection_resource_failure_does_not_escape_native_callback` | monkeypatch `load_js_files` 抛 `FileNotFoundError`/`ValueError` | `before_load`、`loaded` 仍被 set（不悬挂窗口）；`run_js` 未被调用；无新线程被启动；日志含 `Failed to load pywebview JavaScript` |
| `test_injection_failure_releases_loaded`（fail_on=1/2/None） | `run_js` 第一次或第二次抛 `RuntimeError` | `loaded.wait(2)` 必须返回 True——首段注入失败也要释放 loaded，否则 `events.loaded.wait()` 永久阻塞测试 |

## 3. `load_js_files` 的三个边界（122-149 行）

```python
def test_invalid_js_template_identifies_the_resource(tmp_path, monkeypatch):
    script = tmp_path / 'customize 2.js'
    script.write_text('var selectText = %(text_select)s;', encoding='utf-8')
    monkeypatch.setattr(util, 'get_js_dir', lambda: str(tmp_path))
    with pytest.raises(WebViewException, match='customize 2.js') as caught:
        util.load_js_files(_JS_WINDOW, 'cocoa')
    assert isinstance(caught.value.__cause__, KeyError)
```

1. **占位符缺失**：自定义 JS 文件里写了 `%(text_select)s` 而该平台（cocoa）不支持此占位符 → `WebViewException` 消息点名 `customize 2.js`，`__cause__` 是原始 `KeyError`（报错可溯源）。
2. **必备文件缺失**：只有 `custom.js` 没有 `api.js`/`finish.js` → 异常消息 `api.js, finish.js not found`。
3. **目录含 glob 元字符**（`app [1]`）：断言 `[` `]` 不会被当作通配符误展开，`js_code == 'var loaded = true;'` 精确相等。

## 4. `TestParseFileType`（152-188 行）

文件对话框过滤器 `parse_file_type('Images (*.png)')` → `('Images', '*.png')`。

- 合法边界：多扩展名分号串（`*.png;*.jpg`）、多级点号（`*.tar.gz`）、`(*)`、描述中含数字与连续空格。
- 非法输入（9 组参数化）：空串、无括号、只有括号无描述、缺右括号、描述含连字符、扩展名无点、`;` 开头——统一 `ValueError('is not a valid file filter')`。

## 5. `TestCreateCookie`（191-322 行）

`create_cookie` 接受**两种输入形态**：后端给的 cookie 字典（Win/Android）、Set-Cookie 头字符串（GTK/Qt）。核心断言口径：

| 用例 | 锁定的行为 |
|---|---|
| `test_session_cookie_omits_expires` | `expires=None`（会话 cookie）不得序列化成字面量 `'None'` |
| `test_persistent_cookie_keeps_expires` | 真实过期串原样保留 |
| `test_set_cookie_header_with_json_value` | **JSON 值** `{"key":"value"}` 在 `SimpleCookie` 直解时会被截断，`create_cookie` 必须完整保留 |
| `test_quoted_value_with_semicolon` | 带引号值里的 `;` 不当分隔符 |
| `test_zero_expiry_is_not_treated_as_session_cookie` | `0` 是真实的 falsy 过期值，不得与 `None` 混同被归一化 |
| `test_unspecified_samesite_is_omitted` | 后端报告不了 samesite 时不得输出 `SameSite=None` |
| `test_cookie_attributes` | 返回 `SimpleCookie`，且 `cookie.name/.value/.domain/...` 是**类型化属性**（expires 为 aware datetime） |
| `test_cookie_expiry_without_timezone` | 无时区过期串按 UTC 解释 |
| `test_cookie_flags_with_empty_value` | `Secure=` 空值仍是 flag；但**引号内**的 flag 文本不算属性（反注入） |
| `test_unparsable_cookie_is_empty` | 解析失败返回空 cookie，属性访问抛 `ValueError('empty')` |
| `test_cookie_max_age` | GTK/Qt 只报 Max-Age 时 `max_age=3600` 且 `expires is None` |

## 6. `TestBridgeTokenValidation`（325-370 行）

三个断言构成令牌模型的核心闭环（与 [06-safety三重令牌与来源校验](../API专题解析/06-safety三重令牌与来源校验.md) 互为印证）：

1. **`test_call_needs_the_document_token_and_url`**（7 组参数化）：
   - 正确文档令牌 + 可信 URL → 接受；
   - 同源其他页面（`/other-page`）→ 接受（信任按 origin，不按完整 URL）；
   - 错令牌 → 拒；**会话令牌 `_TOKEN` 不是桥令牌** → 拒；`None` 令牌 → 拒；无 URL → 拒；不可信 URL → 拒。
2. **`test_navigation_revokes_document_token`**：`_invalidate_js_api()` 后旧文档令牌立即失效（`is_js_bridge_token_valid` 返回 False），`about:blank` 白名单也被清。
3. **`test_result_is_sent_only_to_the_calling_document`**：结果回传脚本必须
   - 不含 `eval(`（页面可覆写 `window.eval` 偷改）；
   - 含 `_bridgeToken === "document-token"` 守卫；
   - 只允许来源 `["https://trusted.example"]`。
   - `test_callback_id_is_a_quoted_property_key`：回调 ID 经 `json.dumps` 转义成带引号的属性键，注入 `"]; } window.captured = "secret"; //` 这类恶意 ID 无法逃出字符串。

## 7. `TestJsBridgeHardening`（373-899 行）——最大的一组

### 7.1 方法名白名单（398-431 行）

`_js_api_names`（frozenset）是唯一分发依据：

- 广告过的 `public`、`child.method` → 分发并执行；
- `_private`、`child._hidden`、`_calls.append`、`child`、`public.__call__` → 全拒（下划线开头、嵌套私有、点号注入 `__call__` 都到不了真实对象）；
- `test_names_match_inject_pywebview`：白名单与 `inject_pywebview` 广告给 JS 的函数清单**逐字相同**（解析 finish 脚本第二行的 JSON 与 `window._js_api_names` 相等）。

### 7.2 `pywebviewStateUpdate` 无法触达私有属性（433-447 行）

用 `'key': '_State__event_handlers'`（name-mangling 私有名）发起状态更新：真实处理器列表对象不变，仅普通键被写入 `None`——**页面只能写普通键，不能替换对象内部**。

### 7.3 外部 URL 打开（449-475 行）

`util.open_external_url`：
- 放行：`http(s)://`、`mailto:`；
- 拒绝：`file:///...bat`、`ms-settings:`、`javascript:`、`Windows\calc.exe`、`/usr/bin/xterm`、空串——全部不调用 `webbrowser.open`。

### 7.4 origin 归一化 `js_api_origin`（477-500 行，18 组参数化）

大小写归一、`:443` 默认端口去除、IPv6 展开（`[0:0:0:0:0:0:0:1]`→`[::1]`）、**整数 IP 归一**（`http://2130706433/`→`127.0.0.1`，防 DNS rebinding 变体）、IDN punycode（`bücher`→`xn--bcher-kva`）、非法输入返回 `'invalid:'`、`file://` 路径归一化（`..` 折叠、空格转 `%20`）。

### 7.5 `is_js_api_allowed` 与白名单（502-578 行）

- `ALLOWED_ORIGINS` 与窗口 `_js_api_origins` 并集判定；`'*'` 全放行且 `js_api_guard` 返回 `'true'`；
- `test_html_trust_is_document_specific`：`_allow_js_api_on(url)` 信任**精确到文档**——`file:///app/index.html#section` 可信，`file:///app/untrusted.html` 不可信；
- `test_ambiguous_unicode_origin_never_authorizes_another_host`：配置里写 `faß.example` 时，`fass.example` 与 `faß.example` 都不可信（punycode 归一后无匹配）；
- `test_html_base_uri_origin_is_trusted`：`load_html(html, base_uri)` 后 base_uri 的 origin 自动可信；
- `test_python_loaded_origin_is_granted_unless_plain_remote_http`：Python 侧加载的 https/localhost/[::1] 自动可信，**普通远程 http 不自动可信**（防中间人）；
- `test_ambiguous...`/`test_https_with_ignored_ssl_errors_warns`：`IGNORE_SSL_ERRORS=True` 时放行 https 但记 WARNING。

### 7.6 窗口移动与服务器生命周期（580-620 行）

- `test_window_move_from_a_page`：`pywebviewMoveWindow` **无需令牌**（任何页面可拖无边框窗），但夹紧到屏幕总范围（`[1e12,-1e12]`→`(3200,-2104)`）、非法参数（`['x',{}]`、`[1]`）拒动、`frameless=False` 时拒动。
- `test_stopping_a_window_server_revokes_its_origin`：`_stop_server()` 停服务器后，**该 origin 从所有窗口**（含 other）的 `_js_api_origins` 中除名——窗口 A 的本地服务器 origin 不能残留给窗口 B 用。

### 7.7 受限页与 drop 事件（622-738 行）

- 受限页脚本**不含 `_TOKEN`、不含 state 内容**，但保留 `window.pywebview = {`（DOM API 可用、桥 API 不可用）；只有窗口真有 js_api 时才发 WARNING；
- `test_dom_calls_are_accepted_from_any_origin`：`pywebviewEventHandler`、`pywebviewAsyncCallback` 是**免 origin 校验**的 DOM 内部通道；
- `test_drop_paths_reach_every_drop_listener`：`_dnd_state['paths']` 由**事件 timestamp 标识**——同 timestamp 的两次 drop 共享路径映射、新 timestamp 不得复用旧路径、换文档令牌后同 timestamp 也不复用（防跨文档路径串用）；
- `test_api_and_state_calls_need_an_allowed_origin`：`target` 与 `pywebviewStateUpdate` 无可信来源时静默拒绝（函数未调用、state 未写入）。

### 7.8 结果回传（834-873 行）

`_reply` 用正则 `\]\((\{.*\})\) \}$` 从发往页面的脚本里抠出 JSON 尾巴：

- 成功：`{'value': <json>}`，无 `isError`；参数化含引号、反斜杠、换行、`\u2028`、嵌套 dict——**全部必须 JSON 往返无损**；
- 失败：`{'isError': True, 'value': json({'name','message','stack'})}`，stack 里含 `Traceback`；
- `test_state_delete_from_the_page_is_not_sent_back`：页面发起的 `pywebviewStateDelete` 不得再触发反向回传（否则死循环）。

### 7.9 protected 方法与 load_url 目录（757-826 行）

- `test_protected_window_methods_are_not_callable_from_js`：`load_url/load_html/expose/evaluate_js/run_js/get_cookies` 不进 `_js_api_names`，二次 `inject_pywebview` 各发一条 `is protected` 警告；`expose(getattr(window, name))` 抛 `SecurityException`；对照 `window.minimize` 在名单内。`gui.load_url/load_html/get_cookies` 全程未被调用。
- `test_load_url_stays_within_the_served_folder`：文件服务器只服务 `root_path` 内路径，越出抛 `SecurityException`；`root_path=None` 的应用服务器启动新文件服务器；Windows 跨盘符 `commonpath` 抛 `ValueError` 也按越界处理。

## 8. `TestLocalTlsCert`（902-938 行）

`ssl=True` 时 `set_local_tls_cert(certfile)` 记录本地证书 DER；`is_local_tls_cert` 只信任**这一张**证书（其他证书、None 均拒）；`start()` 不带 ssl 时 `set_local_tls_cert(None)` 清除记忆。`pem_to_der` 做 PEM→DER 转换，CRLF 兼容，垃圾输入返回 None。

## 9. `TestWindowApiCall`（941-1016 行）

装饰器 `_api_call` 的行为契约：

- 无 GUI 时 `window.show()` 立即抛 `WebViewException('GUI is not initialized')`，**不进入事件等待**（`wait` 被 mock 成 AssertionError 证明未被调用）；
- 事件 `wait` 超时抛 `failed to start`，后端方法不被调用；
- `get_cookies`/`evaluate_js` 这类页面方法在 `before_show`（页面未加载的 blocking handler）中抛 `cannot be called before the page has loaded`；而 `get_current_url` 在同一位置可用；
- `test_evaluate_js_script_ends_with_its_value`：android-webkit 渲染器把脚本包成 `(function() {...return pywebview.stringify(value);})()`（函数返回值语义），其余后端脚本以 `pywebview.stringify(value);` 结尾且**不得含 return**（语句求值语义）。

## 10. `TestLoadUrlServer`（1019-1073 行）

`load_url` 的服务器复用规则：运行中的应用服务器把本地路径当路由（不重启服务器）；停止的/无 root_path 的服务器被替换（旧 `server.stop()` 被调）。

## 11. `TestState` / `TestEvent`（1076-1171 行）

`State` 与 `Event` 的纯单元级断言（实机联测见 [06-state共享状态测试](06-state共享状态测试.md) 与 [10-事件生命周期与死锁测试](10-事件生命周期与死锁测试.md)）：

- State：同值不重发；`loaded` 前的变更在 loaded 后一次性发送；delete 脚本为 `delete window.pywebview.state["__pywebviewHaltUpdate__a"]`；删除不存在的键抛 `AttributeError`/`KeyError`；`state -= handler` 后 handler 不再被调。
- Event：`__len__`、重复 `__sub__` 警告 `not found`、协程 handler 拒绝（`TypeError`）；blocking 事件 `set()` 返回**是否有 handler 取消**（`False`=全部同意继续，`True`=被取消）。

## 12. `TestGuilib`（1174-1275 行）

不导入任何真实后端（`_import_backend` 全部 monkeypatch），专测**选择顺序**：

| 系统/环境 | 尝试顺序 |
|---|---|
| Darwin | `cocoa → qt` |
| Darwin + `PYWEBVIEW_GUI=QT` | `qt → cocoa` |
| Linux | `gtk → qt`；KDE 会话则 `qt → gtk` |
| Windows | `winforms → winui3`；`PYWEBVIEW_GUI=qt` 时 qt 优先；`=winui3` 只试 winui3 |
| Windows + `PYWEBVIEW_GUI=edgechromium` | 仍试 `['winforms']`（edgechromium 是渲染器名而非后端名）且无 cef 退役提示 |
| Windows + `PYWEBVIEW_GUI=cef` | 提示 `support has been removed` |
| Android（`sys.getandroidapilevel` 存在） | 只试 `['android']` |
| Plan9 | `WebViewException('Unsupported platform')`，零尝试 |

其余断言：`initialize('qt')` 强制参数覆盖环境变量并设置 `forced_gui_`；只有预期错误类型（如 ImportError）才回退，意外 `RuntimeError` 直接抛；`_import_backend` 按名导入 `webview.platforms.<name>`。

## 13. `TestHelpers`（1278-1350 行）

- `ImmutableDict`：已有键可改、**新键与删除抛 KeyError**（webview.settings 的容器语义）；
- `is_local_url`：路径（含绝对路径与 WSGI 可调用）为 True，http(s)/file/about/None 为 False；
- `sort_js_files`：固定序 `api.js → state.js → finish.js`，再按路径排 `a.js`、`lib/b.js`；
- `inject_base_uri`（7 组）：有 `<head>` 插 head；无 head 有 `<html>` 插 html 后；只有 body/裸文本时前置；**已有 `<base>` 不重复注入**；
- `interop_dll_path`：pyinstaller（`sys._MEIPASS`）与 cx_freeze（`sys.frozen`+`sys.executable`）两种冻结态都能定位 `Test.Interop.dll`；找不到抛 `FileNotFoundError` 点名 dll。

## 14. 排错锚点

| 症状 | 先看哪条断言 | 对应实现 |
|---|---|---|
| 页面调 `pywebview.api.x()` 无反应 | §6 令牌参数化矩阵：令牌错/URL 错/导航后未重注入 | `is_js_bridge_token_valid`、`_invalidate_js_api` |
| 调私有方法担心被触达 | §7.1 白名单组 | `js_bridge_call` 的 `_js_api_names` 检查 |
| cookie 值被截断 | §5 JSON 值用例 | `create_cookie` |
| 冻结态 (PyInstaller) 找不到 Interop.dll | §13 | `interop_dll_path` |
| `events.loaded` 卡死 | §2 fail_on=1/2 | `inject_pywebview` 失败释放 loaded |
| KDE 下选错后端 | §12 顺序表 | `guilib.initialize` |
| drop 事件路径串了 | §7.7 timestamp 机制 | `_dnd_state` |

## 15. 与相邻专题的边界

- 实机 `expose`/token 集成测试 → [02-expose与token测试](02-expose与token测试.md)；
- 实机 `js_api_origins`（`window._js_api_origins` 注入面）→ [03-js_api_origins来源校验测试](03-js_api_origins来源校验测试.md)；
- State/Event 实机联测 → [06](06-state共享状态测试.md)、[10](10-事件生命周期与死锁测试.md)；
- 桥接安全机制的源码级实现 → [../API专题解析/06-safety三重令牌与来源校验](../API专题解析/06-safety三重令牌与来源校验.md)。

本篇只保留「无 GUI、纯函数级」的断言口径。
