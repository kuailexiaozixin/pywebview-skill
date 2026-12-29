# 09 · DOM 操作 API

> 核心：`dom/dom.py`（DOM 类）、`dom/element.py`（Element 类）、`dom/classlist.py`、`dom/propsdict.py`、`dom/__init__.py`（ManipulationMode、DOMEventHandler、_dnd_state）、`js/api.js` 的 `_getNodeId` / `_insertNode`。

## 1. DOM 类（dom/dom.py:9-91）

```python
class DOM:
    _serializable = False

    def __init__(self, window: Any) -> None:
        self.__window = window
        window.events.loaded += self.__on_loaded
        self._elements: dict[str, Element] = {}

    def __on_loaded(self) -> None:
        self._elements = {}
```

- `DOM` 绑定 `window`，并在 `events.loaded` 时重置 `_elements` 缓存（导航后旧节点失效）。
- 核心访问器（`window`/`document`/`body`）：
  ```python
  @property
  def body(self) -> Element:
      return self.__element('body')

  @property
  def document(self) -> Element:
      return self.__element('document')

  @property
  def window(self) -> Element:
      return self.__element('window')

  def __element(self, node_id: str) -> Element:
      """Return the element registered for node_id, or a new one."""
      element = self._elements.get(node_id)
      return element if element is not None else Element(self.__window, node_id)
  ```
- **注意**：`__element` 没有注册过就创建 `Element(self.__window, node_id)`；如果节点不存在（如 `document`），返回 `Element` 但其 `_exists` 为 `False`（因为 `document` 在 `__init__` 中被注册？见下）。

实际：当 `window`/`document`/`body` 的 Element 被注册后，后续访问返回已注册的 Element；未注册时新建 Element（但属性访问会被 `_exists` 装饰器拦截，返回 None）。

## 2. DOM 类的方法（dom.py:37-91）

### 2.1 create_element（dom.py:37-64）

```python
def create_element(self, html: str, parent: Element | str | None = None,
                   mode: ManipulationMode = ManipulationMode.LastChild) -> Element:
    if not self.__window.events.loaded.wait(20):
        raise WebViewException('The page has not loaded')
    if isinstance(parent, Element):
        parent_command = parent._query_command
    elif isinstance(parent, str):
        parent_command = f'var element = document.querySelector({json.dumps(parent)});'
    else:
        parent_command = 'var element = document.body;'
    if not isinstance(html, str):
        html = str(html)
    node_id = self.__window.evaluate_js(
        f"""
            {parent_command};
            var template = document.createElement('template');
            template.innerHTML = {json.dumps(html)}.trim();
            var newElement = template.content.firstChild;
            pywebview._insertNode(newElement, element, '{mode.value}')
            pywebview._getNodeId(newElement);
        """
    )
    return Element(self.__window, node_id)
```

- 通过 JS 创建 `<template>` 容器，取第一个子元素作为新节点，再调用 `pywebview._insertNode(newElement, element, mode.value)` 插入到父节点。
- 返回新 Element（带新 node_id）。

### 2.2 get_element / get_elements（dom.py:68-91）

```python
def get_element(self, selector: str) -> Element | None:
    node_id = self.__window.evaluate_js(
        f"""
            var element = document.querySelector({json.dumps(selector)});
            pywebview._getNodeId(element);
        """
    )
    return Element(self.__window, node_id) if node_id else None

def get_elements(self, selector: str) -> list[Element]:
    code = f"""
        var elements = document.querySelectorAll({json.dumps(selector)});
        nodeIds = [];
        for (var i = 0; i < elements.length; i++) {{
            var nodeId = pywebview._getNodeId(elements[i]);
            nodeIds.push(nodeId);
        }}
        nodeIds
    """
    node_ids = self.__window.evaluate_js(code)
    return [Element(self.__window, node_id) for node_id in node_ids]
```

- `get_element` 用 `querySelector`，`get_elements` 用 `querySelectorAll`。
- `node_id` 从 `pywebview._getNodeId(element)` 获取，Element 构造时注册到 `_elements`（见下面）。

## 3. Element 类（dom/element.py:1-512）

### 3.1 初始化与内部状态（element.py:52-83）

```python
class Element:
    def __init__(self, window: Any, node_id: str) -> None:
        self._window = window
        self.events = EventContainer()
        self._node_id = node_id
        self._query_command = rf"""
            var element;
            if ('{self._node_id}' === 'document') {{ element = document; }}
            else if ('{self._node_id}' === 'window') {{ element = window; }}
            else if ('{self._node_id}' === 'body') {{ element = document.body; }}
            else {{ element = document.querySelector('[data-pywebview-id="{self._node_id}"]'); }}
        """
        self._event_handlers: defaultdict[str, list[Callable[..., Any]]] = defaultdict(list)
        self._event_listeners: dict[str, tuple[str, Callable]] = {}
        self._exists = True
        self._classes = ClassList(self)
        self._style = PropsDict(self, DOMPropType.Style)
        self._attributes = PropsDict(self, DOMPropType.Attribute)
        self.__original_display = None
        self.__generate_events()
```

- `_query_command` 是 JS 模板，每次属性访问前先通过它取出 DOM 元素。
- `_event_handlers` / `_event_listeners` 用于管理事件订阅。

### 3.2 属性访问（element.py:84-190）

- `tag` / `id` / `classes` / `attributes` / `style` / `tabindex` / `text` / `value` / `visible` / `focused` / `children` / `parent` / `next` / `previous`。
- 每个 getter 都是 ``self._window.evaluate_js(f'{self._query_command}; <JS表达式>')``，结果 JSON 解析后返回 Python 值。
- setter 类方法用 ``self._window.run_js(...)`` 直接执行 JS，注意用 ``escape_string`` 转义字符串值。

### 3.3 操作方法（element.py:253-376）

- `hide()`：保存 ``element.style.display``，然后设置 ``'none'``。
- `show()`：若当前 display 为 `'none'`，恢复保存的 display（或 `'block'`）。
- `toggle()`：切换 show/hide。
- `append(html, mode=ManipulationMode.LastChild)`：委托 `dom.create_element(html, self, mode)`。
- `empty()`：``self._window.run_js(f"{self._query_command}; element.innerHTML = ''")``。
- `remove()`：执行 ``element.remove()``，并清理 `_elements` 注册与事件处理器。
- `copy(target, mode=ManipulationMode.LastChild, id=None)`：``element.cloneNode(true)``，可选设置 `id`（通过 `newElement.id = ...` 或 `removeAttribute('id')`），再插入到目标。
- `move(target, mode)`：将当前元素插入到 target 之前/之后。

### 3.4 事件注册（element.py:387-472）

```python
def on(self, event: str, callback: Callable | DOMEventHandler) -> None:
    if not all(map(callable, [callback])):
        raise TypeError('Parameter must be a function')
    ...
    handler_id = secrets.token_hex(8)
    callback_func = f"function(e) {{ window.pywebview._jsApiCallback('pywebviewEventHandler', {{ event: e, nodeId: '{self._node_id}', handlerId: '{handler_id}' }}, 'eventHandler') }}"
    ...
    registered = self._window.evaluate_js(
        f"""
        {self._query_command};
        var handlerId = '{handler_id}';
        if (element) {{
            pywebview._eventHandlers[handlerId] = (function(callback) {{
                return function(e) {{
                    {prevent_default}
                    {stop_propagation}
                    callback(e);
                }})({callback_func});
            }})();
            element.addEventListener('{escape_string(event)}', pywebview._eventHandlers[handlerId]);
        }};
        !!element;
        """
    )
    if registered:
        self._event_handlers[event].append(callback)
        self._event_listeners[handler_id] = (event, callback)
```

- `DOMEventHandler` 的额外选项：``callback``，``prevent_default``，``stop_propagation``，``stop_immediate_propagation``，``debounce``。
- `on` 后元素获得 DOM 事件处理能力，并记录 handler_id。

```python
def off(self, event: str, callback: Callable) -> None:
    self._share_listeners()
    handler_id = next(
        (listener_id for listener_id, listener in reversed(self._event_listeners.items())
         if listener == (event, callback)),
        None,
    )
    if not handler_id:
        return
    self._window.run_js( ... element.removeEventListener(event, callback); delete pywebview._eventHandlers[handlerId] ...)
    del self._event_listeners[handler_id]
    self._event_handlers[event].remove(callback)
```

- 通过 ``reversed(self._event_listeners.items())`` 找到最新匹配的 handler_id。
- 事件类型在 `dom/event.py: DOMEvent` 中提供 `__add__` / `__sub__` 支持 `element.on('click', handler)` 风格的复合订阅。

## 4. Drop 拖拽文件（dom/__init__.py:23 + js/api.js:58-67 + webview2core.py:133-140）

Drop 的完整链路：

1. 页面上对某个元素 `on('drop', handler)`，注册 handler_id。
2. 前端 Drop 事件携带 `event.dataTransfer.files`。
3. `window.pywebview._jsApiCallback`（api.js）检测 `params.event instanceof Event && params.event.type === 'drop' && params.event.dataTransfer.files`，调用 `chrome.webview.postMessageWithAdditionalObjects('FilesDropped', params.event.dataTransfer.files)`（WebView2 后端专用）。
4. WebView2 后端收到后，通过 `_extract_dropped_files` 提取本地文件路径，存到 `_dnd_state['paths']`（webview2core.py:133-140）。
5. Python 端 `js_bridge_call` 中，func_name == `'pywebviewEventHandler'` 且 event.type == 'drop' 时，匹配 `dataTransfer.files` 中的文件名到 `_dnd_state['paths']`，把本地路径写入 `file['pywebviewFullPath']`。
6. handler 收到 event 后（含 `pywebviewFullPath`），执行 callback。

## 5. ClassList 与 PropsDict

### ClassList（classlist.py:12-54）

```python
class ClassList:
    def __init__(self, element: Element, classes: Iterable[str] | None = None):
        self.__element = element
        if classes:
            classes = escape_string(' '.join(classes))
            self.__element._window.evaluate_js(f"{self.__element._query_command}; element.className = '{classes}'")
    def append(self, cls): ...
    def remove(self, cls): ...
    def toggle(self, cls): ...
    def __get_classes(self): return self.__element._window.evaluate_js(f'{self.__element._query_command}; Array.prototype.slice.call(element.classList)')
```

- 通过 `element.classList.add/remove/toggle` 操作类。

### PropsDict（propsdict.py:15-145）

- `PropsDict(element, DOMPropType.Style)`：读取样式使用 `window.getComputedStyle(element)` 枚举所有已计算属性（跳过空值）；写入按 CSS 属性名 → camelCase 映射后设置 `element.style[camelCase]`。
- `PropsDict(element, DOMPropType.Attribute)`：读取 `element.attributes`（跳过 `data-pywebview-id`），写入为 `setAttribute(key, value)`；值为 None/undefined 时 `removeAttribute(key)`。
- `null` 删除：通过 `__delitem__` → `self.update({key: self.__empty})`，`self.__empty` 对 Style 为 `''`（移除该样式），对 Attribute 为 `None`（removeAttribute）。

## 6. 依赖关系图

```text
DOM.create_element
  → evaluate_js(template.innerHTML)
  → pywebview._insertNode / _getNodeId

Element 属性
  → evaluate_js(query_command + JS 表达式)

Element.on/off
  → evaluate_js(pywebview._eventHandlers[handlerId] = wrapper)
  → element.addEventListener(...)

Drop
  → api.js: postMessageWithAdditionalObjects('FilesDropped', files)
  → webview2core._route_script_message → _extract_dropped_files
  → js_bridge_call: pywebviewEventHandler with event.dataTransfer.files
  → handler 读取 file.pywebviewFullPath
```

## 7. 常见排错锚点

| 现象 | 原因 |
|---|---|
| `Element not found` | 节点未注册或已移除 |
| `pywebview._insertNode` 报错 | mode 非法（应为 LAST_CHILD/FIRST_CHILD/BEFORE/AFTER/REPLACE） |
| 元素属性 getter 返回空 | 节点不存在或属性名错误 |
| 事件注册后未触发 | 事件名无效或元素已移除 |
| Drop 文件没有本地路径 | 需 `dataTransfer.files` 的 Drop 事件通过 `postMessageWithAdditionalObjects` 传递 |