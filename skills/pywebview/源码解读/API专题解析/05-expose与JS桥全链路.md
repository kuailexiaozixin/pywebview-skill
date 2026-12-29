# 05 · expose() 与 JS 桥全链路

> 分工说明：本篇聚焦 `expose()` 的 Python 侧与 `inject_pywebview()` 注入主流程（`bridge_token`、`restricted` 判定、`load_js_files` 调用）；`webview/js/` 目录 5 个 JS 文件的**逐段实现**（`stringify` 序列化引擎、`state.js` Proxy、`customize.js` 三平台拖拽特判、`finish.js` 的 `pywebviewready` 派发、第三方 `domJSON`）、Python 端模板插值的占位符全集与 `js_bridge_call` 七路分派，见 [12-js注入层与模板插值](12-js注入层与模板插值.md)。

## 1. expose() —— 暴露 Python 函数给前端（window.py:600-622）

```python
@_protected
def expose(self, *functions: Callable[..., Any]) -> None:
    if not all(map(callable, functions)):
        raise TypeError('Parameter must be a function')
    protected = [func.__name__ for func in functions if is_protected(func)]
    if protected:
        raise SecurityException(protected_message(', '.join(protected)))
    func_list: list[dict[str, Any]] = []
    with self._expose_lock:
        for func in functions:
            self._functions[func.__name__] = func
            func_list.append({'func': func.__name__, 'params': get_args(func)})
    if self.events.loaded.is_set() and not self._run_js_api_js(
        f'window.pywebview._createApi({func_list})'
    ):
        logger.warning(
            'Exposed functions are not available on %s. Add its origin to '
            "webview.settings['ALLOWED_ORIGINS'] to allow them.",
            self._js_api_document_url or 'the current page',
        )
```

- `@_protected`：`expose()` 本身不可被前端直接调用，只能由 Python 调用。
- `is_protected(func)` 检查的是被 `@_protected` 标记的 Window 方法（如 `load_url`/`evaluate_js`），防止前端绕过沙箱。
- `get_args(func)` 用 `inspect.getfullargspec(func).args` 取参数名（util.py:582-584），发到前端只声明 `length`，不声明函数体（函数体留在 Python 侧，JS 只生成 proxy —— 见 api.js `_createApi`）。

## 2. inject_pywebview() —— 全文档注入（util.py:587-721）

这是最核心的一篇：

```python
def inject_pywebview(platform: str, window: Window, url: str | None = None) -> None:
    exposed_objects: set[int] = set()
    def get_functions(obj, base_name='', functions=None, depth=0):
        if functions is None:
            functions = {}
        if depth > webview.settings['JS_API_MAX_DEPTH']:
            logger.warning(
                f'Maximum js_api attribute depth ({webview.settings["JS_API_MAX_DEPTH"]}) reached '
                f'while exposing "{base_name}". Nested attributes below this depth are not exposed. '
                'Increase webview.settings["JS_API_MAX_DEPTH"] if this is intended.'
            )
            return functions
        if id(obj) in exposed_objects:
            return functions
        exposed_objects.add(id(obj))
        for name in dir(obj):
            try:
                full_name = f'{base_name}.{name}' if base_name else name
                if name.startswith('_'): continue
                if name == 'native' and isinstance(obj, webview.Window): continue
                attr = getattr(obj, name)
                if not getattr(attr, '_serializable', True): continue
                if is_protected(attr):
                    if full_name not in window._protected_warned:
                        window._protected_warned.add(full_name)
                        logger.warning(protected_message(full_name))
                    continue
                if inspect.ismethod(attr) or inspect.isfunction(attr):
                    functions[full_name] = get_args(attr)[1:]
                elif inspect.isclass(attr) or (
                    isinstance(attr, object) and not callable(attr) and hasattr(attr, '__module__')
                ):
                    get_functions(attr, full_name, functions, depth + 1)
            except Exception as e:
                logger.error(f'Error while processing {full_name}: {e}')
                continue
        return functions
```

1. **递归枚举 ``js_api`` 对象**：从 `window._js_api` 递归走可访问属性，记录可序列化的方法与嵌套对象路径（如 `foo.bar.baz`），跳过 `_` 开头、`native`、`_serializable=False`、`is_protected` 的成员，并用 `id()` 环检测防止路径爆炸（issue #1838）。`_protected_warned` 避免对同一成员反复告警。
2. **JS_API_MAX_DEPTH**：默认 10 层，超出后 logger.warning 并不再向下递归，防止前端注入失控。
3. **generate_func()**（util.py:657-667）：受限则 `window._js_api_names = frozenset()` 并返回 `[]`；否则 `functions = get_functions(window._js_api)`，先存 `window._js_api_names = frozenset(functions)`（桥只分发这里登记的名字，见 `js_bridge_call`），再合并 `window._functions`（expose 后注册的），编译成 `[{'func': name, 'params': params}, ...]`。

```python
def generate_js_object():
    try:
        if window._js_api_token != bridge_token:
            return
        window.run_js(js_code)
        with window._expose_lock:
            if window._js_api_token != bridge_token:
                return
            func_list = generate_func()
            window.run_js(finish_script % {'functions': json.dumps(func_list)})
            window.events.loaded.set()
            logger.debug('loaded event fired')
    except Exception as e:
        logger.exception(e)
        window.events.loaded.set()
```

- 全局会话令牌 `_TOKEN`（util.py:44）与文档级 `bridge_token = uuid4().hex`（util.py:707）一起注入；先执行 `js_code`（api.js 等），再执行 `finish_script`（finish.js 完成 _createApi 注册并触发 pywebviewready）。
- 每次导航会重置 `bridge_token`（见 `window.py:_invalidate_js_api`），旧页面能够注入但新页面注入会注入新的 token，旧 token 的桥调用会被 `is_js_bridge_token_valid` 拒绝。

## 3. 受限页面判定（util.py:685-701）

```python
window.events.before_load.set()
restricted = url is not None and not is_js_api_allowed(window, url)
window._js_api_restricted = restricted
window._js_api_document_url = url
if restricted:
    # 只有窗口确实有 js_api/函数/状态时才值得 warning
    uses_js_api = window._js_api is not None or bool(window._functions) or bool(window.state)
    (logger.warning if uses_js_api else logger.debug)(
        'window.pywebview.api, window.pywebview.token and window.state are not available '
        "on %s. Add its origin to webview.settings['ALLOWED_ORIGINS'] to allow them.", url)
else:
    window._js_api_pending_html = False
```

- `is_js_api_allowed` → `_js_api_trusted_origins(window)`：若 `ALLOWED_ORIGINS` 含 `*`，返回 None（全部信任）；否则取窗口自允许来源（`_js_api_origins`，来自 `_allow_js_api_on`）并加上配置来源（来自 `ALLOWED_ORIGINS`），最后减去 `'invalid:'`。
- `js_api_auto_origin(url)`（util.py:511-537）：非 loopback 的普通 http 不会自动授信（防止中间人篡改，会 warning 提示加白名单）；https 若开了 `IGNORE_SSL_ERRORS` 也会 warning。
- 受限页面仍能拿到 `window.pywebview` 对象（DOM API、`evaluate_js` 返回值都能用），但 `window.pywebview.api`、`window.pywebview.token`、`window.pywebview.state` 全被拒绝。
- 注入后对非受限页面再套一层 guard（util.py:710-714）：`js_code = guard + js_code`、`finish_script = guard.replace('%','%%') + finish_script`，防止页面在脚本执行前又导航到不允许的来源。

## 4. JS 侧桥：api.js 逐段拆解（js/api.js）

### 4.1 `_createApi(funcList)`（api.js:9-47）

```javascript
function apiFunction(funcName, paramCount) {
  var func = function () {
    var id = (Math.random() + '').substring(2);
    var promise = new Promise(function (resolve, reject) {
      window.pywebview._checkValue(funcName, resolve, reject, id);
    });
    window.pywebview._jsApiCallback(funcName, Array.prototype.slice.call(arguments), id);
    return promise;
  };
  try { Object.defineProperty(func, 'length', { value: paramCount }); } catch (e) {}
  return func;
}
```

- 生成闭包代理（不是 `new Function`，支持 CSP 不允许 eval 的环境），每次调用产生唯一 `id`，发起 `_jsApiCallback`，返回 Promise。
- 逐层构建嵌套对象（`foo.bar.baz`）：`funcName.split('.')` → `reduce` 建层级 → 挂到 `window.pywebview.api`，同时在 `_returnValuesCallbacks[funcName] = {}` 建回调桶。

### 4.2 `_jsApiCallback(funcName, params, id)`（api.js:49-103）

平台分发到各平台的原生桥：

| 平台 (window.pywebview.platform) | 原生桥实现 |
|---|---|
| `qtwebkit` / `android-webkit` | `window.external.call(funcName, stringify(params), id, token)` |
| `edgechromium` / `winui3` | 若参数是 `drop` 事件且带 `dataTransfer.files`，先 `chrome.webview.postMessageWithAdditionalObjects('FilesDropped', files)`；然后 `window.chrome.webview.postMessage([funcName, stringify(params), id, token])` |
| `cocoa` / `gtkwebkit2` | `window.webkit.messageHandlers.jsBridge.postMessage(stringify({funcName, params, id, token}))` |
| `qtwebengine` | 优先 `window.pywebview._QWebChannel.objects.external.call(...)`，否则 `setTimeout(..., 100)` 延迟重试 |

### 4.3 `_checkValue(funcName, resolve, reject, id)`（api.js:105-123）

把 Python 侧 `js_bridge_call` 的返回（`{'value': ...}` 或 `{'isError': True, 'value': ...}`）映射为 Promise `resolve` / `reject`；异常时还原 `Error` 的 `name` / `stack`。

### 4.4 `stringify()`（api.js:135-226）

- JS 侧把任意值序列化为 JSON 字符串，再返回给 Python 侧二次 `json.loads`。
- 处理 DOM 节点（`pywebview.domJSON.toJSON`）、数组类对象（NodeList / HTMLCollection）、循环引用（`ancestors` 检测返回 `[Circular Reference]`）、window 引用。

### 4.5 `_getNodeId` / `_insertNode` / `_loadCss` / `_processElements` / `_debounce`（api.js:228-304）

为 DOM 操作提供：节点给每个元素贴 `data-pywebview-id`（缺失则随机生成，最多 11 字符）、按 `LAST_CHILD/FIRST_CHILD/BEFORE/AFTER/REPLACE` 插入节点、`_loadCss` 轮询 `document.readyState` 后注入 style、序列化元素列表、`_debounce` 做函数防抖。

### 4.6 `finish.js`（js/finish.js）

```javascript
window.pywebview._createApi(JSON.parse('%(functions)s'));

if (window.pywebview.platform == 'qtwebengine') {
  new QWebChannel(qt.webChannelTransport, function(channel) {
      window.pywebview._QWebChannel = channel;
      window.dispatchEvent(new CustomEvent('pywebviewready'));
  });
} else {
  window.dispatchEvent(new CustomEvent('pywebviewready'));
}
```

把 Python 导出的函数列表注册为 proxy，qtwebengine 平台还要先建 QWebChannel，然后统一触发 `pywebviewready` 自定义事件。

## 5. 返回值与异常回传（util.py:849-1001）

```python
def js_bridge_call(window, func_name, param, value_id, token=None, source_url=None):
    if func_name == 'pywebviewMoveWindow':     # frameless 窗口拖拽，无需 token
        move = _page_window_move(window, param)
        if move is not None:
            window.move(*move)
        return
    if not is_js_bridge_token_valid(window, token): return
    if source_url is None or (
        func_name not in DOM_BRIDGE_CALLS and not _is_trusted_document(window, source_url)
    ):
        logger.error('Rejected JS bridge call from %s: origin is not allowed', source_url)
        return
    if func_name == 'pywebviewEventHandler':        # DOM 事件回传（含 drop 文件路径匹配）
        ...
    if func_name == 'pywebviewAsyncCallback':       # evaluate_js Promise 结果回传
        ...
    if func_name == 'pywebviewStateUpdate':         # window.state.x = v 变更回传
        window.state._set_state_value(param['key'], param['value'], False)
        return
    if func_name == 'pywebviewStateDelete':         # del window.state.key 回传
        window.state._delete_state_value(param, False)
        return
    func = window._functions.get(func_name)        # expose 的业务函数
    if func is None and func_name in window._js_api_names:  # 嵌套对象方法
        func = window._js_api
        for attr in func_name.split('.'): func = getattr(func, attr, None)
    def _call():
        try:
            retval = {'value': json.dumps(call_maybe_async(func, *param))}
        except Exception as e:
            stack = traceback.format_exc()
            logger.error(stack)
            error = {'message': str(e), 'name': type(e).__name__, 'stack': stack}
            retval = {'isError': True, 'value': json.dumps(error)}
        window.run_js(   # 把结果投回页面，带 document guard + token，防止页面导航后投错
            f'if (({js_api_guard(window, document=True)}) && window.pywebview && '
            f'window.pywebview._bridgeToken === {json.dumps(token)}) {{ '
            f'window.pywebview._returnValuesCallbacks'
            f'[{json.dumps(func_name)}][{json.dumps(value_id)}]({json.dumps(retval)}) }}'
        )
    Thread(target=_call).start()
```

- 业务函数执行在后台线程，避免阻塞 UI；结果经 `run_js` 投回页面，并验证页面尚未导航（`document=True` 绑定旧 token）。
- DOM 事件与异步回调用 `DOM_BRIDGE_CALLS = frozenset(('pywebviewEventHandler', 'pywebviewAsyncCallback'))` 白名单（util.py:846），不要求受信文档（允许受限页面上报事件、返回求值结果）。
- `is_js_bridge_token_valid` 用 `hmac.compare_digest` 做定时比较，防止时序攻击。

## 6. 完整调用链图

```text
Python: expose(fn)                    window.expose()
  │  (window._functions[name] = fn)
  ▼
inject_pywebview()                  util.py:inject_pywebview
  ├─ get_functions(window._js_api)  → 递归扫描可暴露方法
  ├─ bridge_token = uuid4().hex
  ├─ load_js_files(window, platform, restricted)  → api.js + state.js + ...
  ├─ generate_js_object() (线程)
  │    ├─ window.run_js(js_code)             → api.js 注册 window.pywebview
  │    └─ window.run_js(finish_script % {'functions': ...})
  └─ window.events.loaded.set()
  ▼
前端调用 window.pywebview.api.foo(x)
  │  → api.js: apiFunction → Promise + _jsApiCallback
  ▼
平台原生桥 (edgechromium: on_script_notify → _route_script_message)
  ├─ js_bridge_call(window, func_name, params, id, token, source_url)
  │   ├─ token 校验 (hmac.compare_digest)
  │   ├─ 来源信任校验 (_is_trusted_document)
  │   ├─ 分发：EventHandler / AsyncCallback / StateUpdate / Delete / 业务函数
  │   └─ 业务函数后台执行 → result JSON → window.run_js(guard + token + document match)
  ▼
前端 Promise resolve / reject
```

## 7. 常见排错锚点

| 现象 | 源码位置 |
|---|---|
| 前端 `window.pywebview.api.xxx` 是空对象 | `inject_pywebview` `restricted` 判定，`ALLOWED_ORIGINS` 未加来源；`get_functions` 过滤了 `native`、`_`、`_serializable=False`、`is_protected` 成员 |
| 调用 js_api 报错 "JS API not allowed" | util.py:712 注入前 guard `if (!(js_api_guard(window))) throw` |
| 暴露函数调用后无响应 / Promise 不 resolve | `js_bridge_call` 的返回投递用 `document=True`，页面导航后旧 token 不匹配会丢弃 |
| 前端 `window.pywebview.token` 与 Python `_TOKEN` 不一致 | `util.py:44` `_TOKEN = uuid4().hex` 是会话级令牌，每次导航重新注入 |
| JS 端 "Cannot read property 'api' of undefined" | `finish.js` 未执行或 api.js 未加载；`window.pywebviewready` 未触发 |
