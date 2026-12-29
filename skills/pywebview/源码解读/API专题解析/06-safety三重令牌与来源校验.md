# 06 · 安全体系三重令牌与来源校验

## 1. 三重令牌体系

```text
Layer 1: _TOKEN          → window.pywebview.token（会话令牌，注入到 api.js 模板）
Layer 2: bridge_token    → window.pywebview._bridgeToken（文档令牌，每次注入新生成）
Layer 3: ALLOWED_ORIGINS → 页面来源白名单（决定该文档能否使用 JS API）
```

### 1.1 会话令牌 (_TOKEN)

```python
# util.py:44
_TOKEN = uuid4().hex
```

- **生成**：`pywebview` 模块导入时生成一个 32 字符十六进制随机字符串，作为当前会话级令牌。
- **注入**：`load_js_files` 在格式化 `api.js` 时，非受限页面填 `token: '%(token)s'`（利用 `_TOKEN`），受限页面填空字符串（util.py:1035）。
- **作用**：在 **JS→Python** 通信时，Python 侧与文档令牌一起校验，防止跨页面注入攻击。

### 1.2 文档令牌 (bridge_token)

```python
# inject_pywebview() (util.py:707)
bridge_token = uuid4().hex
window._js_api_token = bridge_token
```

- **生成**：每次 **注入** 时生成新令牌，与会话令牌（`_TOKEN`）区分。
- **注入**：填入 `window.pywebview._bridgeToken`（util.py:1036）。
- **作用**：`js_bridge_call` 时，Python 端用 `hmac.compare_digest(token, window._js_api_token)` 确认请求是否为当前文档的授权请求（util.py:724-731）。
- 每次导航会通过 `window.py:_invalidate_js_api` 重置 `bridge_token`（05 篇见重写）；旧页面拿旧 token 的桥调用会被拒绝。

### 1.3 页面白名单 (ALLOWED_ORIGINS)

```python
# settings.py
settings = ImmutableDict({
    'ALLOWED_ORIGINS': [],
    ...
})
```

- **默认行为**：白名单为空时，只有自动授信的页面（同源、loopback http、https + IGNORE_SSL_ERRORS）才能使用 JS API；并非“所有来源都允”。
- **白名单规则**：`ALLOWED_ORIGINS` 列表的每项必须是完整的 origin（`http(s)://host[:port]`），不支持通配符或路径匹配；若列表里含 `*`，返回 `None`，即全部来源均信任（util.py:540-545）。

### 1.4 页面自检 (_is_js_api_allowed / _js_api_trusted_origins)

```python
def _js_api_trusted_origins(window: Window) -> set[str] | None:
    allowed = webview.settings['ALLOWED_ORIGINS']
    if '*' in allowed:
        return None
    return (window._js_api_origins | {js_api_origin(origin) for origin in allowed}) - {'invalid:'}

def is_js_api_allowed(window: Window, url: str | None) -> bool:
    trusted = _js_api_trusted_origins(window)
    return trusted is None or js_api_origin(url) in trusted
```

- **白名单来源集合**：窗口自允许来源（`window._js_api_origins`，由 `js_api_auto_origin` 计算，仅限同源或 loopback/https）与配置白名单（`ALLOWED_ORIGINS`）的并集，再减去 `'invalid:'`。
- **若白名单为空且不含 `*`**：`trusted` 为一个集合（可能为空），此时只有自动授信且注册过的页面 origin 才允许。
- **若白名单含 `*`**：`trusted is None`，`is_js_api_allowed` 返回 True，所有来源均允许使用 JS API。

### 1.5 _is_trusted_document() 与 _js_api_guard

```python
def _is_trusted_document(window: Window, source_url: str) -> bool:
    if window._js_api_restricted:
        return False
    if window._js_api_document_url is None:  # injected without URL
        return is_js_api_allowed(window, source_url)
    return js_api_origin(source_url) == js_api_origin(window._js_api_document_url)
```

- **受限页面红线**：若注入时 `restricted=True`（如从外部链接进入），即使白名单允许，仍禁止 JS API。
- **文档自检**：若页面注入时没有明确来源（如 `about:blank`），则通过 `is_js_api_allowed` 判断是否允许使用 JS API。

```python
def js_api_guard(window: Window, document: bool = False) -> str:
    if document and window._js_api_document_url is not None:
        trusted: set[str] | None = {js_api_origin(window._js_api_document_url)}
    else:
        trusted = _js_api_trusted_origins(window)
    if trusted is None:
        return 'true'  # 所有来源都允许
    origins = sorted(origin for origin in trusted if origin.startswith(('http://', 'https://')))
    documents = sorted(trusted - set(origins))
    return (
        '(function (o, d) { var l = window.location, i; '
        'if (window !== window.top) { return false } '
        'for (i = 0; i < o.length; i++) { if (o[i] === l.origin) { return true } } '
        'for (i = 0; i < d.length; i++) { '
        'if (d[i] === l.href || d[i] + l.hash === l.href) { return true } } '
        'return false }})({json.dumps(origins)}, {json.dumps(documents)})'
    )
```

- **返回值**：
  - `'true'`：所有来源均可使用 JS API。
  - `'false'`：不允许任何来源使用。
  - 具体字符串：如 `'http://example.com:8080'` 或 `'http://example.com, https://example.org'`。
- **用法**：`js_bridge_call` 的返回投递用 `js_api_guard(window, document=True)`，确保结果只投回注入时的那份文档；页面导航后旧 token 不匹配会丢弃（05 篇第 5 章）。

## 2. _js_bridge_call() 与安全检查（util.py:849-1001）

```python
def js_bridge_call(window: Window, func_name, param, value_id, token=None, source_url=None) -> None:
    # 1. 窗口 UI 消息（frameless 拖拽）不需要 token
    if func_name == 'pywebviewMoveWindow':
        move = _page_window_move(window, param)
        if move is not None:
            window.move(*move)
        return

    # 2. 令牌校验 (token) —— hmac.compare_digest
    if not is_js_bridge_token_valid(window, token):
        return

    # 3. 来源白名单 —— 只有 DOM_BRIDGE_CALLS 或受信文档才继续
    if source_url is None or (
        func_name not in DOM_BRIDGE_CALLS and not _is_trusted_document(window, source_url)
    ):
        logger.error('Rejected JS bridge call from %s: origin is not allowed', source_url)
        return

    # 4. 业务逻辑分发
    if func_name == 'pywebviewEventHandler':
        ...
    elif func_name == 'pywebviewAsyncCallback':
        ...
    elif func_name == 'pywebviewStateUpdate':
        window.state._set_state_value(param['key'], param['value'], False)
        return
    elif func_name == 'pywebviewStateDelete':
        window.state._delete_state_value(param, False)
        return
    # 业务函数（expose）
    func = window._functions.get(func_name)
    if func is None and func_name in window._js_api_names:  # 嵌套对象方法
        func = window._js_api
        for attr in func_name.split('.'):
            func = getattr(func, attr, None)
            if func is None:
                break
    def _call():
        try:
            retval = {'value': json.dumps(call_maybe_async(func, *param))}
        except Exception as e:
            stack = traceback.format_exc()
            logger.error(stack)
            error = {'message': str(e), 'name': type(e).__name__, 'stack': stack}
            retval = {'isError': True, 'value': json.dumps(error)}
        window.run_js(
            f'if (({js_api_guard(window, document=True)}) && window.pywebview && '
            f'window.pywebview._bridgeToken === {json.dumps(token)}) {{ '
            f'window.pywebview._returnValuesCallbacks'
            f'[{json.dumps(func_name)}][{json.dumps(value_id)}]({json.dumps(retval)}) }}'
        )
    Thread(target=_call).start()
```

- **DOM_BRIDGE_CALLS** = `frozenset(('pywebviewEventHandler', 'pywebviewAsyncCallback'))`（util.py:846）：不要求受信文档，允许受限页面上报事件、返回求值结果。
- **状态更新/删除**：`pywebviewStateUpdate` / `pywebviewStateDelete` 直接写入 `window.state`（util.py:953-967），亦属 DOM_BRIDGE_CALLS。
- **异常处理**：`js_bridge_call` 捕获所有异常并记录日志，不抛异常给前端，只返回错误对象（util.py:982-988）。
- **业务函数执行在后台线程**，避免阻塞 UI；结果经 `run_js` 投回页面。

## 3. 安全红线

| 红线 | 说明 |
|---|---|
| **无效/缺失令牌** | `is_js_bridge_token_valid` 返回 False → 立即返回，不执行任何桥调用 |
| **受限页面** | `_is_trusted_document` 返回 False → 拒绝非 DOM_BRIDGE_CALLS 的调用 |
| **白名单不匹配** | `js_api_origin(url) not in trusted` → `is_js_api_allowed` 返回 False |
| **导航后旧请求** | `js_api_guard(window, document=True)` 为 false 且 `_bridgeToken` 不匹配 → 结果不投递 |

## 4. 白名单配置建议

- **开发环境**：设置 `webview.settings['ALLOWED_ORIGINS'] = ['http://127.0.0.1:8000']`，确保本地开发服务器能调用 API。
- **生产环境**：使用 **HTTPS** 并配置 `ALLOWED_ORIGINS = ['https://myapp.example.com']`，禁止所有非 HTTPS 来源。
- **内部系统**：若需要跨域（如微服务），使用 **内部白名单**（不暴露到公网）或 **专用子域名** 并强制 HTTPS。

## 5. 常见排错锚点

| 症状 | 可能原因 | 检查点 |
|---|---|---|
| 前端调用 `window.pywebview.api.foo()` 报 `undefined` | 未通过 `inject_pywebview()` 或 `restricted=True`，白名单未匹配 | `ALLOWED_ORIGINS`，页面 origin |
| Python 侧日志报 `Rejected JS bridge call from 192.168.1.10:54321` | 令牌不匹配或来源未注册 | `_js_api_token`，`source_url`，`_is_trusted_document` |
| `pywebviewStateUpdate` 不生效 | `window.state` 未更新或 `state` 未注册事件 | util.py:953-967 |
| `pywebviewStateDelete` 报错 | `window.state` 已被删除或未注册 | util.py:961-967 |
