# 02 · create_window() 与 Window 构造

> 入口：[`webview/__init__.py: create_window()`](../../pywebview/webview/__init__.py)；核心：`window.py` 的 `Window.__init__` 与 `_initialize`。

## 1. create_window() 参数合法性检查（__init__.py:475-477）

```python
valid_color = r'^#(?:[0-9a-fA-F]{3}){1,2}$'
if not re.match(valid_color, background_color):
    raise ValueError(f'{background_color} is not a valid hex triplet color')
```

- 颜色必须形如 `#RGB` 或 `#RRGGBB`。
- 其余参数全部透传到 `Window(...)`，并被逐一赋回默认值。关键默认值：`width=800`、`height=600`、`resizable=True`、`min_size=(200,100)`、`frameless=False`、`easy_drag=True`、`shadow=True`、`focus=True`、`background_color='#FFFFFF'`、`text_select=False`、`transparent=False`、`zoomable=False`、`draggable=False`、`vibrancy=False`、`confirm_close=False`、`minimized=False`、`maximized=False`、`on_top=False`、`hidden=False`、`fullscreen=False`。

## 2. uid 生成（__init__.py:481）

```python
uid = 'master' if len(windows) == 0 else 'child_' + uuid4().hex[:8]
```

- 第一个窗口的 uid 固定为 `'master'`。
- 后续窗口 uid 形如 `child_ab12cd34`。

## 3. Window.__init__ 的全部字段（window.py:109-230）

`Window.__init__` 接收 35 个位置参数，逐一落到属性：

| 参数 | 属性 | 备注 |
|---|---|---|
| `uid` | `self.uid` | 唯一标识 |
| `title` | `self._title` | 只读属性 `title` 返回它 |
| `url` / `html` | `self.original_url` / `self.html` | 至少一个非空 |
| `width` / `height` | `self.initial_width` / `self.initial_height` | 初始尺寸 |
| `x` / `y` | `self.initial_x` / `self.initial_y` | 初始位置，可用 None |
| `resizable` | `self.resizable` | 建窗时定值 |
| `fullscreen` / `minimized` / `maximized` | `self.fullscreen` / `self._minimized` / `self._maximized` | 状态预置 |
| `min_size` | `self.min_size` | 元组 (200,100) |
| `hidden` / `frameless` / `easy_drag` / `shadow` / `focus` | `self.hidden` / `self.frameless` / `self.easy_drag` / `self.shadow` / `self.focus` | 外观与行为开关 |
| `on_top` | `self.on_top` | 有 getter/setter |
| `confirm_close` | `self.confirm_close` | 关窗前弹确认 |
| `background_color` | `self.background_color` | 正则校验过 |
| `js_api` | `self._js_api` | JS 侧暴露的 Python 对象 |
| `text_select` / `transparent` / `zoomable` / `draggable` / `vibrancy` | 各属性 | 外观开关 |
| `menu` | `self.menu` | 列表，默认空 |
| `server` / `http_port` / `server_args` | `self._server_class` / `self._http_port` / `self._server_args` | 单窗独立服务器配置 |
| `screen` | `self.screen` | 多显示器定位 |

## 4. 事件容器的建立（window.py:198-224）

```python
self.events = EventContainer()
self.events.closed = Event(self)
self.events.closing = Event(self, True, 'closing')
self.events.loaded = Event(self)
self.events.before_load = Event(self, True, 'before_load')
self.events.before_show = Event(self, True, 'before_show')
self.events.initialized = Event(self, True, 'initialized')
self.events.shown = Event(self)
self.events.minimized = Event(self)
self.events.maximized = Event(self)
self.events.restored = Event(self)
self.events.resized = Event(self)
self.events.moved = Event(self)
self.events.request_sent = Event(self, True, 'request_sent')
self.events.response_received = Event(self)
```

- ``blocking=True`` 的事件（``closing`` / ``before_load`` / ``before_show`` / ``initialized`` / ``request_sent``）不允许注册异步 handler；handler 返回 ``False`` 会取消事件。
- ``events.loaded._internal.append(self._webview_loaded.set)``：``_webview_loaded`` 是在 ``loaded`` 事件内部触发时设置的线程事件，供 ``clear_data()`` 等待首帧加载完成。

```python
# A minimized window stays maximized, so that it is maximized again when restored
self.events.minimized._internal.append(lambda: setattr(self, '_minimized', True))
self.events.maximized._internal.append(lambda: self.__set_window_state(False, True))
self.events.restored._internal.append(lambda: self.__set_window_state(False, False))
```

## 5. 状态对象与 DOM 装配（window.py:227-230）

```python
self._expose_lock = Lock()
self.dom = DOM(self)
self.gui: Any = None
self.native: Any = None
self._state = State(self)
```

- ``DOM`` 实例绑定 ``window`` 并订阅 ``events.loaded`` 重置元素缓存（[`dom.py: DOM.__init__`](../../pywebview/webview/dom/dom.py)）。
- ``State`` 与 ``native`` 的 ``None`` 状态在 ``before_show`` 之前不可用。

## 6. _initialize()（window.py:232-249）

```python
def _initialize(self, gui: Any, server: http.BottleServer | None = None):
    self.gui = gui
    self.localization = original_localization.copy()
    if self.localization_override:
        self.localization.update(self.localization_override)
    if is_app(self.original_url) and (server is None or server == http.global_server):
        server = self._create_server(self.original_url)
    elif server is None:
        server = http.global_server
    self._server = server
    self.real_url = self._resolve_url(self.original_url)
    self._allow_js_api_on(self.real_url)
    abort = self.events.initialized.set(gui.renderer)
    return not abort
```

- 关键一步：``self.real_url = self._resolve_url(self.original_url)`` 把 WSGI app 或本地文件路径映射为服务器地址；``_allow_js_api_on`` 根据该 URL 决定 JS API 的来源白名单。
- ``self.events.initialized.set(gui.renderer)``：内部回调立即把后端 renderer 注入；若 handler 返回 ``False``，返回 ``False`` 让调用方（``start()`` 或 ``create_window()``）取消该窗口。

## 7. 非主线程的立即建窗路径（__init__.py:521-540）

```python
# This immediately creates the window only if `start` has already been called
if threading.current_thread().name != 'MainThread' and guilib:
    ...
    if not window._initialize(gui=guilib, server=server_instance):
        windows.remove(window)
        return None
    guilib.create_window(window)
```

- 若 ``start()`` 已执行（``guilib`` 已赋值）且当前不在主线程，``create_window()`` 会在当前线程里直接初始化并创建窗口，用于回调式创建。
- 此时若是 WSGI app 或本地文件 URL，会在当前线程为该窗口单独启动一个 ``BottleServer``（``window._create_server(url)``）。
- ``windows.remove(window)`` 在窗口被取消时回滚全局列表。

## 8. 依赖关系图

```text
create_window(title, url|html, ..., background_color)
 ├─ regex 校验 background_color
 ├─ uid = 'master' | 'child_' + hex[:8]
 ├─ Window(uid, title, url, html, width, height, x, y, ...)
 │    ├─ events 容器（blocking 标志）
 │    ├─ DOM / State 装配
 │    └─ gui=None / native=None 初始化
 ├─ windows.append(window)
 └─ 若非主线程且 guilib 已初始化 → 立即 _initialize + guilib.create_window
```

## 9. 常见排错锚点

| 现象 | 源码位置 |
|---|---|
| ``ValueError: #GGGG is not a valid hex triplet color`` | __init__.py:476 |
| 取消窗口（``initialized`` handler 返回 False） | window.py:248-249 + __init__.py:536-539 |
| ``window.native`` 在 ``before_show`` 之前为 None | window.py:229 |
| ``window.real_url`` 对 HTML 窗口为 None | window.py:147-148 |
