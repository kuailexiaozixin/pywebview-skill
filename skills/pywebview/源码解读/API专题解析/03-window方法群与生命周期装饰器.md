# 03 · window方法群与生命周期装饰器

## 1. 生命周期装饰器的实现（window.py:47-84）

```python
def _api_call(event_type: str, needs_page: bool = False) -> Callable[[WindowFunc[P, T]], WindowFunc[P, T]]:
    def decorator(function):
        @wraps(function)
        def wrapper(self: Window, *args: P.args, **kwargs: P.kwargs) -> T:
            event = getattr(self.events, event_type)
            if not event.is_set():
                if in_blocking_handler():
                    # A blocking handler holds up the very events being waited for
                    # (before_show runs before shown, before_load before loaded),
                    # so it calls through to the backend directly.
                    if needs_page:
                        raise WebViewException(
                            f'{function.__name__}() cannot be called before the page has loaded')
                    elif self.gui is None and current_thread() is main_thread():
                        raise WebViewException('GUI is not initialized')
                elif not event.wait(20):
                    raise WebViewException('Main window failed to start')
            if self.gui is None:
                raise WebViewException('GUI is not initialized')
            return function(self, *args, **kwargs)
        return wrapper
    return decorator

_shown_call = _api_call('shown')
_loaded_call = _api_call('loaded')
_before_load_call = _api_call('before_load')
```

### 关键语义：
1. 装饰器包装的方法在事件 `is_set()` 之前先等待（最多 20 秒），超时抛 `Main window failed to start`。
2. 若当前线程处于 blocking handler（见 [07](07-event系统Event.md)），说明主循环被阻塞，不能再等待，直接放行 —— 这正是避免死锁的机制。
3. `needs_page=True` 的装饰器在 blocking handler 内调用时直接抛 `cannot be called before the page has loaded`。
4. 事件 `loaded` 与 `before_load` 的关系：`loaded` 在首帧 HTML 加载完成后设置（见 `event.py` 的内部回调），而 `before_load` 在导航开始前设置。

## 2. 哪些方法挂哪些装饰器（window.py:251-510 节选）

| 方法 | 装饰器 | 说明 |
|---|---|---|
| `width` / `height` | `@property` + `@_shown_call` | 只读 getter，读取后端 `gui.get_size(uid)` |
| `x` / `y` | `@property` + `@_shown_call` | 只读 getter，读取 `gui.get_position(uid)` |
| `title` setter | `@title.setter` + `@_loaded_call` | 写标题需页面已加载 |
| `load_url` / `load_html` | `@_protected` + `@_shown_call` | 受保护，不在 JS API 暴露 |
| `get_cookies` | `@_protected` + `@_loaded_call` + `_api_call('loaded', needs_page=True)` | 受保护且需要页面已加载 |
| `run_js` | `@_protected` + `@_before_load_call` | 不受页面要求（`run_js` 不等待 loaded） |
| `evaluate_js` | `@_protected` + `@_api_call('loaded', needs_page=True)` | 受保护，需要页面已加载 |
| `set_title` | `@_shown_call` | 只等 shown |
| `clear_cookies` | `@_loaded_call` | 等 loaded |
| `get_current_url` | `@_loaded_call` | 等 loaded |
| `destroy` / `show` / `hide` / `resize` / `move` / `maximize` / `minimize` / `restore` / `toggle_fullscreen` | `@_shown_call` | 几何与窗口状态，等窗口已显示 |
| `create_confirmation_dialog` | `@_shown_call` | 等 shown |
| `create_file_dialog` | `@_shown_call` | 等 shown |

## 3. 几何与状态方法的实现

### 3.1 resize（window.py:424-437）

```python
def resize(self, width: int, height: int, fix_point: FixPoint = FixPoint.NORTH | FixPoint.WEST) -> None:
    self.gui.resize(width, height, self.uid, fix_point)
```

- `FixPoint` 是 `window.py:101` 的 `Flag` 枚举：`NORTH`/`WEST`/`EAST`/`SOUTH`，可 ``|`` 组合。
- 缺省锚定为窗口原点（左上）。

### 3.2 move / maximize / minimize / restore / toggle_fullscreen（window.py:438-465）

```python
def maximize(self) -> None: self.gui.maximize(self.uid)
def minimize(self) -> None: self.gui.minimize(self.uid)
def restore(self) -> None: self.gui.restore(self.uid)
def toggle_fullscreen(self) -> None: self.gui.toggle_fullscreen(self.uid)
def move(self, x: int, y: int) -> None: self.gui.move(x, y, self.uid)
```

### 3.3 set_title（window.py:370-377）

```python
@_shown_call
def set_title(self, title: str) -> None:
    self._title = title
    self.gui.set_title(title, self.uid)
```

注意：setter 版本（`title` property setter）挂 `@_loaded_call`，所以写标题需页面已加载。

## 4. load_url / load_html（window.py:318-359）

```python
@_protected
@_shown_call
def load_url(self, url: str) -> None:
    if is_app(url) or (is_local_url(url) and not self._can_serve(url)):
        self._stop_server()
        self._create_server(url)
    self.real_url = self._resolve_url(url)
    self._js_api_pending_html = False
    self._allow_js_api_on(self.real_url)
    self.events.loaded.clear()
    self.events.before_load.clear()
    logger.debug(f'Loading URL: {self.real_url}')
    self.gui.load_url(self.real_url, self.uid)
```

```python
@_protected
@_shown_call
def load_html(self, html: str, base_uri: str | None = None) -> None:
    if base_uri is None:
        base_uri = get_base_uri()
    self.real_url = None
    self._invalidate_js_api()
    self._allow_js_api_on(None)
    self._allow_js_api_on(base_uri)
    self.events.loaded.clear()
    self.events.before_load.clear()
    logger.debug(f'Loading HTML: {html[:30]}')
    self.gui.load_html(html, base_uri, self.uid)
```

- `load_url` 会停掉该窗口独立的服务器（若 URL 从本地文件变）并重新建服务。
- `load_html` 不设 `real_url`（HTML 的"来源"是 base_uri）。
- `_invalidate_js_api()` 会清掉 token、trusted origins 与 `about:blank` 信任（window.py:645-652）。
- `_allow_js_api_on` 根据新 URL 重新决定 JS API 来源白名单。

## 5. get_cookies / clear_cookies（window.py:378-383）

```python
@_loaded_call
def clear_cookies(self):
    return self.gui.clear_cookies(self.uid)

@_protected
@_api_call('loaded', needs_page=True)
def get_cookies(self) -> list[Cookie]:
    return [cookie for cookie in self.gui.get_cookies(self.uid) if cookie]
```

## 6. create_file_dialog / create_confirmation_dialog（window.py:559-598）

```python
@_shown_call
def create_confirmation_dialog(self, title: str, message: str) -> bool:
    return self.gui.create_confirmation_dialog(title, message, self.uid)

@_shown_call
def create_file_dialog(self, dialog_type: int = 10, directory: str = '',
                       allow_multiple: bool = False, save_filename: str = '',
                       file_types: Sequence[str] = tuple()) -> Sequence[str] | None:
    for f in file_types:
        parse_file_type(f)
    if not os.path.exists(directory):
        directory = ''
    return self.gui.create_file_dialog(
        dialog_type, directory, allow_multiple, save_filename, file_types, self.uid)
```

- `dialog_type`：`FileDialog.OPEN`（10）、`FOLDER`（20）、`SAVE`（30）。
- `file_types` 必须是 `('Description (*.ext1;*.ext2)', ...)` 格式，经 `parse_file_type` 校验。
```