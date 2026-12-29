# 07 · 事件系统 Event

> 核心：[`event.py`](../../pywebview/webview/event.py) 的 `Event`、`EventContainer`、`in_blocking_handler`，以及 [`window.py: _api_call`](../../pywebview/webview/window.py) 与之的配合。

## 1. 设计总览

pywebview 的「事件」有两种用法：

1. **窗口事件**（`window.events.loaded` / `shown` / `closing` ...）：由后端在适当时机 `Event.set()` 触发，用户用 `+=` 注册回调。
2. **阻塞型事件**（`should_lock=True`）：handler 必须同步返回，返回值 `False` 可取消该事件（典型：`closing` 返回 `False` 阻止窗口关闭）。

`Event` 内部只有三样东西：`_items`（用户 handler 列表）、`_internal`（内部同步回调，先于 handler 执行）、`_event`（`threading.Event`，用于 `wait()` / `is_set()`）。

## 2. Event.__init__（event.py:40-49）

```python
class Event:
    def __init__(self, window: Any, should_lock: bool = False, name: str = '') -> None:
        self._items: list[Callable[..., Any]] = []
        self._internal: list[Callable[[], None]] = []
        self._should_lock = should_lock
        self._name = name
        self._event = threading.Event()
        self._window = window
```

- `should_lock=True` 即「阻塞型事件」（代码注释称为 blocking event），见 window.py 中 `closing` / `before_load` / `before_show` / `initialized` / `request_sent`。
- `name` 用于错误提示（如 `window.events.closing is a blocking event...`）。
- `_window` 用于 handler 的 `window` 参数自动注入（见 `_execute`）。

## 3. 注册与移除：`+=` / `-=`（event.py:136-152）

```python
def __add__(self, item: Callable[..., Any]) -> Self:
    self._check_handler(item)
    self._items.append(item)
    return self

def __sub__(self, item: Callable[..., Any]) -> Self:
    if item in self._items:
        self._items.remove(item)
    else:
        logger.warning(f'Event handler {item} not found')
    return self

__iadd__ = __add__
__isub__ = __sub__

def __len__(self) -> int:
    return len(self._items)
```

- `_check_handler` 在加 handler 时立即拒绝异步函数（仅阻塞型事件）：
```python
def _check_handler(self, item):
    if self._should_lock and (
        inspect.iscoroutinefunction(item)
        or inspect.iscoroutinefunction(getattr(item, '__call__', None))
    ):
        raise TypeError(self._async_error())
```
- `__len__` 用来判断「此事件是否有用户 handler」——例如 edgechromium 的 `on_web_resource_response` 中 `if not len(self.pywebview_window.events.response_received): return`，无 handler 时避免开销。

## 4. 触发：set() / _execute() / _set_in_thread()（event.py:67-125）

```python
def _execute(self, args, kwargs) -> list[Any]:
    return_values: list[Any] = []
    for func in self._items:
        try:
            parameters = inspect.signature(func).parameters
            if not parameters:
                value = func()
            elif self._window is not None and 'window' in parameters:
                value = func(self._window, *args, **kwargs)
            else:
                value = func(*args, **kwargs)

            if inspect.isawaitable(value):
                if self._should_lock:
                    if inspect.iscoroutine(value):
                        value.close()
                    logger.error(self._async_error())
                    continue
                value = run_async(value)
            return_values.append(value)
        except Exception as e:
            logger.exception(e)
    return return_values
```

关键行为：

1. **参数自适应**：handler 签名里有 `window` 时自动注入 `self._window`；没有参数就直接调用。
2. **阻塞型事件的异步防护**：即使 handler 是普通函数但返回了 coroutine（例如 lambda 包 coroutine），也会被丢弃并记录错误。
3. **非阻塞事件**允许返回 awaitable，由 `run_async`（[`util.py:117`](../../pywebview/webview/util.py)）在事件循环上运行。
4. **异常不逃逸**：任何 handler 抛异常都会被 `logger.exception` 捕获，不影响其他 handler。

```python
def _set_in_thread(self, *args, **kwargs) -> None:
    """Fire a non-blocking event with its handlers run in the calling thread"""
    self._execute(args, kwargs)
    self._event.set()
```

- `_set_in_thread` 与 `set()` 的区别：它在**调用线程内**执行 handler 并置位，用于保证「同一线程连续触发的事件按顺序执行」——具体使用见 `instance.py` 的 `_fire`（`_executor.submit(webview.events.started._set_in_thread, launch)`）。

```python
def set(self, *args, **kwargs) -> bool:
    return_values: list[Any] = []
    for func in self._internal:
        func()                      # ← 内部同步回调（如 _webview_loaded.set）
    if self._items:
        if self._should_lock:
            _blocking_dispatch.depth = getattr(_blocking_dispatch, 'depth', 0) + 1
            try:
                return_values = self._execute(args, kwargs)
            finally:
                _blocking_dispatch.depth -= 1
        else:
            threading.Thread(target=self._execute, args=(args, kwargs)).start()
    self._event.set()
    return any(value is False for value in return_values)
```

要点：

- `_internal` 先执行——顺序保证内部状态（如 `events.loaded._internal` 里的 `_webview_loaded.set`、`minimized` 里的状态更新）先于用户 handler。
- 阻塞型：handler 在**触发线程**同步执行，并用线程局部 `_blocking_dispatch.depth` 计数；任何 handler 返回 `False` → `set()` 返回 `True`（语义：**取消**该事件，调用方据此拒绝操作，如 `closing`）。
- 非阻塞型：handler 在**新线程**执行（`Thread(target=self._execute)`），不阻塞触发线程。

## 5. in_blocking_handler()（event.py:19-25）

```python
_blocking_dispatch = threading.local()

def in_blocking_handler() -> bool:
    return getattr(_blocking_dispatch, 'depth', 0) > 0
```

- 用于检测「当前线程是否正在执行阻塞型事件的 handler」。
- 它是 `@_api_call`（见 [03](03-window方法群与生命周期装饰器.md)）绕过「等待事件」的原因：在 `closing` / `before_show` handler 内调用 `window.x = 1` 时，`shown` 永远不会被置位（handler 阻塞着事件），必须直接放行避免死锁。

## 6. 事件在哪触发（window.py 与后端）

窗口对象在构造时为 13 个事件赋 `Event` 实例（[`window.py:200-214`](../../pywebview/webview/window.py)）：

| 事件 | blocking | 何时由谁 set |
|---|---|---|
| `closed` | 否 | 后端关闭窗口后 |
| `closing` | 是（返回 False 取消关闭） | 用户点关闭，后端调用 |
| `loaded` | 否 | `inject_pywebview` 注入完后 |
| `before_load` | 是 | `inject_pywebview` 开头 |
| `before_show` | 是 | 后端 `create()` 里窗口显示前（winforms.py:860） |
| `initialized` | 是（返回 False 取消窗口） | `Window._initialize` 中（window.py:248） |
| `shown` | 否 | 后端窗口 Shown 事件（winforms.py `on_shown`） |
| `minimized` / `maximized` / `restored` / `resized` / `moved` | 否 | 后端窗口事件 |
| `request_sent` | 是 | 后端资源请求拦截（返回 False → 取消请求） |
| `response_received` | 否 | 后端资源响应完成 |

应用级事件在 `__init__.py:181-183`：`events.started`、`events.quitting`（`quitting` 为 blocking，返回 False 可取消退出）。

## 7. 事件与「已设置」状态：`_events.loaded` 的 clear 逻辑

- `Window.load_url` / `load_html` 会 `events.loaded.clear()` 与 `events.before_load.clear()`（[`window.py:334-335`](../../pywebview/webview/window.py)），让这些事件回到「未触发」状态，等待新页面加载。
- `events.shown` 不会被清除（窗口只显示一次）。

## 8. 依赖关系图

```text
event.py
 ├─ Event._items     ─────────────── 用户 handler（+= 注册）
 ├─ Event._internal  ─────────────── 内部回调（先于 handler 执行）
 ├─ Event.set()      ── 阻塞：本线程 + _blocking_dispatch.depth
 │                    └─ 非阻塞：Thread(_execute)
 ├─ Event.wait()     ── threading.Event
 └─ in_blocking_handler() ── 供 window.py:@_api_call 判死锁
```

## 9. 常见排错锚点

| 现象 | 源码位置 |
|---|---|
| `TypeError: ... is a blocking event and cannot have async handlers` | event.py:60-65（`_check_handler`） |
| `closing` 返回 False 阻止窗口关闭 | event.py:113-125（`any(v is False)`） |
| handler 注册后没收到 `window` 参数 | event.py:71-79（签名里必须写明参数名 `window`） |
| 阻塞 handler 内调用 `window.resize()` 卡死 | 见 `_api_call` 的 `in_blocking_handler()` 分支（window.py:64-71） |
| `events.started` 不在窗口上 | 它是应用级事件，见 `__init__.py:181-183` |
