# 08 · 共享状态 State

> 核心：[`state.py`](../../pywebview/webview/state.py) 的 `State(dict)` 与 [`js/state.js`](../../pywebview/webview/js/state.js) 的 Proxy 实现，以及 `util.py: js_bridge_call` 中 `pywebviewStateUpdate` / `pywebviewStateDelete` 两个分支。`state.js` 的逐行实现（`__pywebviewHaltUpdate__` 双向 halt 机制的 JS 侧细节）另见 [12-js注入层与模板插值 §9](12-js注入层与模板插值.md)。

## 1. 目标与数据流

`window.state` 是一个双向同步的普通字典：

```text
Python: state['key'] = value
   → State.__setitem__ → _set_state_value
   → window._run_js_api_js("window.pywebview.state[<HALT_PREFIX + key>] = JSON.parse(...)")
   → state.js Proxy.set（haltUpdate=true，不反向回传）
   → 页面派发 CustomEvent('change', {detail:{key,value}})

JS: pywebview.state.key = value
   → state.js Proxy.set（haltUpdate=false）
   → 派发 CustomEvent('change')
   → pywebview._jsApiCallback('pywebviewStateUpdate', {key, value}, id)
   → 后端 on_script_notify → js_bridge_call → window.state._set_state_value(key, value, False)
   → _set_state_value 中 should_update_js=False 分支：不再回写 JS，只通知 Python 侧 handler
```

## 2. State(dict) 全方法（state.py:30-115）

```python
class State(dict):
    _serializable = False

    def __init__(self, window: Any) -> None:
        self.__event_handlers: list[Callable[..., Any]] = []
        self.__window = window

    def __notify_handlers(self, type: StateEventType, key: str, value: Any = None) -> None:
        def notify_handlers():
            for handler in self.__event_handlers:
                if callable(handler):
                    call_maybe_async(handler, type, key, value)
        Thread(target=notify_handlers).start()

    def _set_state_value(self, key: str, value: Any, should_update_js: bool = True) -> None:
        if key in self and super().get(key) == value:
            return
        super().__setitem__(key, value)

        if not should_update_js:
            self.__notify_handlers(StateEventType.CHANGE, key, value)
            return

        def update_and_notify():
            self.__window._run_js_api_js(
                f'window.pywebview.state[{json.dumps(_HALT_UPDATE + key)}] = '
                f"JSON.parse('{escape_string(json.dumps(value))}')"
            )
            self.__notify_handlers(StateEventType.CHANGE, key, value)

        if self.__window.events.loaded.is_set():
            update_and_notify()
        else:
            self.__window.events.loaded += update_and_notify

    def _delete_state_value(self, key: str, should_update_js: bool = True) -> Any:
        if key not in self:
            return _MISSING
        old_value = super().pop(key)
        if should_update_js:
            self.__window._run_js_api_js(
                f'delete window.pywebview.state[{json.dumps(_HALT_UPDATE + key)}]'
            )
        self.__notify_handlers(StateEventType.DELETE, key, old_value)
        return old_value

    def __setattr__(self, key: str, value: Any) -> None:
        if key.startswith('_State__'):
            super().__setattr__(key, value)
        else:
            self._set_state_value(key, value)

    def __getattr__(self, key: str) -> Any:
        if key in self:
            return self[key]
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{key}'")

    def __delattr__(self, key: str) -> None:
        if self._delete_state_value(key) is _MISSING:
            raise AttributeError(f"'{type(self).__name__}' object has no attribute '{key}'")

    def __setitem__(self, key: str, value: Any) -> None:
        self._set_state_value(key, value)

    def __delitem__(self, key: str) -> None:
        if self._delete_state_value(key) is _MISSING:
            raise KeyError(key)

    def __add__(self, item: Callable[..., Any]) -> Self:
        self.__event_handlers.append(item)
        return self
    def __sub__(self, item: Callable[..., Any]) -> Self:
        self.__event_handlers.remove(item)
        return self
    __iadd__ = __add__
    __isub__ = __sub__
```

要点：

1. **同值短路**：`if key in self and super().get(key) == value: return` —— 赋值相同值不触发任何通知。
2. **两条路径**：
   - `should_update_js=True`（Python 主动改）：先写 JS 再通知 handler。
   - `should_update_js=False`（JS 改完回传，`js_bridge_call` 的 `pywebviewStateUpdate` 分支传入）：只通知 handler，不再回写 JS（避免回环）。
3. **响应式更新**：`_HALT_UPDATE` 前缀 `'__pywebviewHaltUpdate__'` 由 `state.js` 识别：带前缀的写入不向 Python 回传。
4. **订阅**：`state += handler` / `state -= handler`，handler 签名 `(type, key, value)`，其中 `type` 为 `StateEventType.CHANGE` / `DELETE`（StrEnum，见 state.py:20）。
5. **首次加载前的通知挂起**：若 `events.loaded` 未设置，则把 `update_and_notify` 挂到 `events.loaded +=`，等加载完成后再补写。

## 3. state.js Proxy（state.js:1-69）

```javascript
pywebview.state = (function() {
  function createEventTargetFromJSON(jsonString) {
    var data = JSON.parse(jsonString);
    var eventTarget = new EventTarget();
    for (var key in data) if (data.hasOwnProperty(key)) eventTarget[key] = data[key];
    return eventTarget;
  }
  var initialState = '%(state)s'
  var target = createEventTargetFromJSON(initialState);

  return new Proxy(target, {
    get: function(obj, key) {
      var value = obj[key];
      if (typeof(value) == 'function') return value.bind(obj);
      return value;
    },
    set: function(target, key, value) {
      var haltUpdate = false;
      if (key.indexOf('__pywebviewHaltUpdate__') == 0) {
        key = key.replace('__pywebviewHaltUpdate__', '');
        haltUpdate = true;
      }
      var oldValue = target[key];
      if (oldValue === value) return;
      target[key] = value;
      target.dispatchEvent(new CustomEvent('change', {detail: {key: key, value: value}}))
      if (!haltUpdate) {
        pywebview._jsApiCallback('pywebviewStateUpdate', { key: key, value: value}, (Math.random() + "").substring(2));
      }
      return true;
    },
    deleteProperty: function(target, key) {
      var haltUpdate = false;
      if (key.indexOf('__pywebviewHaltUpdate__') == 0) {
        key = key.replace('__pywebviewHaltUpdate__', '');
        haltUpdate = true;
      }
      if (key in target) {
        var oldValue = target[key];
        delete target[key];
        if (!haltUpdate) {
          pywebview._jsApiCallback('pywebviewStateDelete', key, (Math.random() + "").substring(2));
        }
        target.dispatchEvent(new CustomEvent('delete', {detail: {key: key, value: oldValue}}));
        return true;
      }
      return false;
    }
  })
})();
```

- **底层是 `EventTarget` 实例**：页面可 `pywebview.state.addEventListener('change', e => ...)`。
- **拦截 get**：绑定函数方法（避免 `this` 丢上下文）。
- **拦截 set/deleteProperty**：写入时派发 `change`，删除时派发 `delete`；`haltUpdate` 时只改内存不回调 Python。
- **初始值注入**：`%(state)s` 由 `load_js_files` 用 `escape_string(json.dumps(state))` 填入（util.py:1042-1044）。

## 4. JS 回传在 Python 侧如何落地（util.py:953-967）

```python
if func_name == 'pywebviewStateUpdate':
    try:
        window.state._set_state_value(param['key'], param['value'], False)
    except Exception:
        logger.exception('Error occurred while updating state key %s', param.get('key'))
    return

if func_name == 'pywebviewStateDelete':
    try:
        window.state._delete_state_value(param, False)
    except Exception:
        logger.exception('Error occurred while deleting state key %s', param)
    return
```

- 这两个调用是「DOM_BRIDGE_CALLS 之外」的受限类型，需要先通过 token 与来源信任校验（util.py:872-881）。
- 第二个参数 `False` 即 `should_update_js=False`，防止回环。

## 5. 响应式依赖（DOM 之外的用法）

- `state` 的 Proto 兼容：`window.pywebview.state` 的 `change` / `delete` 事件只作用在 JS 内；Python 侧不订阅 JS 侧事件，只能通过自己的 handler 监听。
- State 的自动同步依赖 `inject_pywebview` 的 `state.js` 注入；`load_js_files(..., restricted=True)` 时注入空字典，不提供初始值（util.py:1043）。

## 6. 依赖关系图

```text
Python: state['k'] = v
  └─ State.__setitem__ → _set_state_value(should_update_js=True)
       ├─ 写 Python dict
       └─ window._run_js_api_js('window.pywebview.state["__pywebviewHaltUpdate__k"] = ...')
            └─ state.js Proxy.set(haltUpdate=true) → 派发 change，无回传

JS: pywebview.state.k = v
  └─ Proxy.set(haltUpdate=false)
       ├─ 派发 change
       └─ _jsApiCallback('pywebviewStateUpdate', {key, value}, id)
            └─ 平台桥 → js_bridge_call → state._set_state_value(key, value, False)
                 └─ 通知 Python handler
```

## 7. 常见排错锚点

| 现象 | 原因 |
|---|---|
| Python 侧修改 state 后 JS 未收到 change | 页面未加载完成时挂在 `events.loaded +=`，首次加载后才补写 |
| JS 改 state 后 Python handler 未触发 | handler 必须由 `state += fn` 注册；签名 `(type, key, value)` |
| 同一 key 反复赋值无通知 | 同值短路（`super().get(key) == value`） |
| `delete state['missing']` 抛 KeyError | `_delete_state_value` 返回 `_MISSING` 时抛 KeyError |
