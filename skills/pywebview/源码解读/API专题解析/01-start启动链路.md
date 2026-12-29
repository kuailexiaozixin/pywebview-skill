# 01 · start() 启动链路

> 入口：[`webview/__init__.py: start()`](../../pywebview/webview/__init__.py)。
> 本篇按执行顺序逐段拆解 ``start()`` 从被调用到 GUI 循环启动的每一步，并下沉到各关键函数的内部实现。

## 1. 签名与前置约束

```python
def start(
    func=None, args=None, localization=None, gui=None, debug=False,
    http_server=False, http_port=None, user_agent=None, private_mode=True,
    storage_path=None, menu=None, server=http.BottleServer, server_args=None,
    ssl=False, icon=None, event_loop=None, single_instance=False,
):
```

- ``func``：GUI 循环启动后立刻在新线程执行的用户函数，可为同步函数或返回 coroutine 的函数。
- ``gui``：强制指定后端，合法值见 ``guilib.GUIType``。
- ``private_mode``：默认 ``True``，关闭持久化；``storage_path``：自定义存储目录。
- ``event_loop``：``asyncio`` 事件循环，用于运行 JS API 的异步函数与事件 handler。
- ``single_instance``：单实例模式，后到的启动把命令行移交给运行中的实例。

## 2. event_loop 校验（__init__.py:249-259）

```python
if event_loop is not None and event_loop.is_running():
    try:
        running_loop = asyncio.get_running_loop()
    except RuntimeError:
        running_loop = None
    if running_loop is event_loop:
        raise WebViewException(
            'event_loop must not be the loop running webview.start(), as start() blocks it. '
            'Run the loop in another thread or omit event_loop.'
        )
```

核心逻辑：``start()`` 会阻塞主线程，若传入的 ``event_loop`` 恰好是当前正在运行的循环，``start()`` 会永远卡在 GUI 循环里无法推进，故显式抛错。

## 3. ``_state`` 全局状态写入（__init__.py:273-292）

```python
_state['debug'] = debug
_state['user_agent'] = user_agent
_state['http_server'] = http_server
_state['private_mode'] = private_mode
if icon:
    _state['icon'] = abspath(icon)
if storage_path:
    __set_storage_path(storage_path)
if debug and not os.environ.get('PYWEBVIEW_LOG'):
    logger.setLevel(logging.DEBUG)
if _state['storage_path'] and _state['private_mode'] and not os.path.exists(_state['storage_path']):
    os.makedirs(_state['storage_path'])
```

- ``_state`` 是模块级 ``ImmutableDict``，``storage_path`` 不存在时 ``__set_storage_path`` 会先尝试 ``os.makedirs`` 再 ``os.access(..., os.W_OK)``，失败抛 ``WebViewException('Storage path ... is not writable')``。
- ``private_mode=True`` 且 ``storage_path`` 已设置时，若目录不存在立即创建（WinUI3/WinForms 后端在窗口关闭时依赖它清理 ``user_data_folder``）。

## 4. 主线程与窗口非空校验（__init__.py:296-300）

```python
if threading.current_thread().name != 'MainThread':
    raise WebViewException('pywebview must be run on a main thread.')
if len(windows) == 0:
    raise WebViewException('You must create a window first before calling this function.')
```

- pywebview 的 GUI 循环必须运行在 Python 主线程（WinForms/WinRT 的 STA 要求）。
- ``create_window()`` 之前至少须有一个窗口已入列 ``windows``。

## 5. 单实例声明与启动事件（__init__.py:302-310）

```python
instance.fire_started(windows[0])
if single_instance:
    if not instance.claim():
        logger.info('Another instance of the application is running, handing over to it')
        instance.end_started()
        return
```

- ``fire_started`` 先入队，保证本进程的启动事件早于后到的移交命令行触发。
- ``instance.claim()`` 在 Windows 上监听命名管道、在 Unix 上监听 ``Unix socket``，进程可继承文件锁防止崩溃残留。返回 ``False`` 表示已有实例运行，本进程将命令行移交后直接退出。

## 6. GUI 后端初始化与 JS 文件预加载（__init__.py:316-327）

```python
set_event_loop(event_loop)
guilib = initialize(gui)
renderer = guilib.renderer
try:
    load_js_files(windows[0], renderer)
except WebViewException:
    raise
except Exception as e:
    raise WebViewException(f'Failed to load pywebview JavaScript files: {e}') from e
```

- ``initialize`` 位于 [`guilib.py`](../../pywebview/webview/guilib.py)：Windows 默认按 ``winforms`` → ``winui3`` 尝试，显式 ``edgechromium`` 则锁定 ``winforms``，显式 ``winui3`` 不 fallback。
- ``load_js_files`` 位于 [`util.py`](../../pywebview/webview/util.py)，提前校验 ``api.js`` 与 ``finish.js`` 是否存在，避免打开窗口后才发现桥接 JS 缺失。

## 7. SSL 证书生成（__init__.py:329-346）

```python
if ssl:
    if not server_args or 'keyfile' not in server_args or 'certfile' not in server_args:
        keyfile, certfile = __generate_ssl_cert()
        generated_ssl_cert = True
        server_args['keyfile'] = keyfile
        server_args['certfile'] = certfile
    else:
        keyfile = server_args['keyfile']
        certfile = server_args['certfile']
        if not os.path.exists(keyfile):
            raise WebViewException(f'The {keyfile} does not exist.')
    _state['ssl'] = True
else:
    keyfile, certfile = None, None
    server_args.pop('keyfile', None)
    server_args.pop('certfile', None)
```

- 未传 ``keyfile`` / ``certfile`` 时，``__generate_ssl_cert()`` 用 ``cryptography`` 库临时生成 RSA 2048 自签证书（CN=127.0.0.1，SAN=localhost），进程退出时 ``os.unlink`` 删除。
- ``_state['ssl'] = True`` 供 HTTP 服务器决定启用 TLS，并经 ``set_local_tls_cert(certfile)`` 缓存 DER 字节用于证书校验。

## 8. 内置 HTTP 服务器（__init__.py:350-376）

```python
urls = [w.original_url for w in windows if isinstance(w.original_url, str)]
has_local_urls = any(is_local_url(w.original_url) for w in windows)
if (http.global_server is None) and (http_server or has_local_urls):
    if not _state['private_mode'] and not http_port:
        try:
            http.start_global_server(
                http_port=settings['DEFAULT_HTTP_PORT'], urls=urls,
                server=server, **server_args)
        except OSError:
            logger.warning(f'Port {settings["DEFAULT_HTTP_PORT"]} is in use, using a random port...')
    if http.global_server is None:
        http.start_global_server(http_port=http_port, urls=urls, server=server, **server_args)
```

- 只有当存在本地 URL 或显式 ``http_server=True`` 时才启动全局服务器。
- 非私有模式且未指定端口时优先使用 ``DEFAULT_HTTP_PORT``（42001），失败回退随机端口（意味着存储不跨会话持久）。
- 服务器实现见 [`http.py: BottleServer.start_server`](../../pywebview/webview/http.py)。

## 9. 各窗口就绪与 TLS 证书下发（__init__.py:378-385）

```python
for window in windows:
    if not window._initialize(guilib):
        return
set_local_tls_cert(None)
if ssl:
    for window in windows:
        window.gui.add_tls_cert(certfile)
```

- ``window._initialize``（[`window.py: _initialize`](../../pywebview/webview/window.py)）完成 URL 解析（``_resolve_url``）并触发 ``events.initialized``，若 handler 返回 ``False`` 则该窗口被取消，``start()`` 直接返回。
- ``set_local_tls_cert(None)``：即使 ``ssl=False`` 也调用，确保重载 ``webview`` 模块时残留的旧证书被清空。

## 10. 多窗口与 func 并发（__init__.py:387-395）

```python
if len(windows) > 1:
    threading.Thread(target=_create_children, args=(windows[1:],)).start()
if func:
    if args is None:
        args = ()
    elif not hasattr(args, '__iter__'):
        args = (args,)
    threading.Thread(target=call_maybe_async, args=(func, *args)).start()
```

- 多窗口时，主窗先启动；子窗等主窗 ``events.shown`` 事件（最多 10 秒，超时抛 ``'Main window failed to load'``）后在后台线程逐个 ``guilib.create_window``。
- ``func`` 被包装进 ``call_maybe_async``，若返回 ``coroutine`` 会被自动放到事件循环执行。

## 11. 主循环阻塞与 finally 清理（__init__.py:397-407）

```python
guilib.create_window(windows[0])
finally:
    stop_event_loop()
    instance.end_started()
    instance.release()
    if generated_ssl_cert:
        for path in (keyfile, certfile):
            if path and os.path.exists(path):
                os.unlink(path)
```

- ``guilib.create_window(windows[0])`` 是真正的阻塞点（Windows 上是 ``WinForms.Application.Run()``，见 [`platforms/winforms.py: create_window`](../../pywebview/webview/platforms/winforms.py)）。
- 无论正常退出还是异常，``finally`` 中依次：停事件循环 → 结束启动事件 → 释放单实例锁 → 清理临时证书。

## 12. 依赖关系图

```text
start()
 ├─ instance.fire_started()          → instance.py（单实例队列）
 ├─ instance.claim()                 → instance.py（命名管道 / Unix socket）
 ├─ set_event_loop()                 → util.py:72
 ├─ initialize(gui)                   → guilib.py:75
 ├─ load_js_files()                  → util.py:1004
 ├─ __generate_ssl_cert()            → __init__.py:545
 ├─ http.start_global_server()       → http.py:200
 ├─ window._initialize()             → window.py:232
 ├─ threading.Thread(_create_children)→ __init__.py:266
 ├─ threading.Thread(call_maybe_async)→ util.py:151
 └─ guilib.create_window()           → platforms/winforms.py:856
```

## 13. 常见排错锚点

| 现象 | 关键源码位置 |
|---|---|
| ``pywebview must be run on a main thread`` | __init__.py:296 |
| ``You must create a window first`` | __init__.py:299 |
| ``Main window failed to load`` | __init__.py:268（`_create_children` 等 shown 超时） |
| ``event_loop must not be the loop running webview.start()`` | __init__.py:256 |
| ``Storage path ... is not writable`` | __init__.py:602 |
