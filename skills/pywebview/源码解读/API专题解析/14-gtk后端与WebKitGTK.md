# 14 · Linux 后端与 WebKitGTK（GTK / WebKit2）

> 核心：[`platforms/gtk.py`](../../pywebview/webview/platforms/gtk.py)（1349 行，2 顶层类 + 104 方法）。基于 PyGObject（`gi` → `Gtk`/`Gdk`/`GLib`/`Gio`）驱动 **WebKit2GTK**（`WebKit2` 4.1，回落 4.0），`renderer = 'gtkwebkit2'`（[gtk.py:63](../../pywebview/webview/platforms/gtk.py)）。本篇覆盖 GI 版本探测与共享 WebContext、主线程 run loop 泵送、`BrowserView` 的信号连接、导航策略双决策、模块级 API。

## 1. 模块级初始化（GI 版本探测，import 即副作用）

```python
import gi
gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
try:
    gi.require_version('WebKit2', '4.1')
    gi.require_version('Soup', '3.0')
except ValueError:
    logger.debug('WebKit2 4.1 not found. Using 4.0.')
    gi.require_version('WebKit2', '4.0')
    gi.require_version('Soup', '2.4')
```

[gtk.py:45-61](../../pywebview/webview/platforms/gtk.py)：**WebKit2 4.1 配 Soup 3.0，4.0 配 Soup 2.4**——WebKit2GTK 与 libsoup 版本必须成对，`require_version` 冲突抛 `ValueError` 才回落到旧档。`os.environ['EGL_LOG_LEVEL'] = 'fatal'`（[gtk.py:29](../../pywebview/webview/platforms/gtk.py)）压制 EGL 噪声日志。`webkit_ver` / `gtk_ver` 取 `get_major/minor/micro_version` 记入日志（[gtk.py:64-71](../../pywebview/webview/platforms/gtk.py)）。

**主线程泵送**（[gtk.py:32-42](../../pywebview/webview/platforms/gtk.py)）：`_wait(semaphore)` 非主线程直接 `acquire`；主线程则 `glib.MainContext.default().iteration(True)` 步进泵 GTK 主循环——与 Cocoa 的 `NSRunLoop` 泵送同构（blocking handler 跑在主线程，结果须靠主循环推进）。

## 2. 共享 WebContext（[gtk.py:82-123](../../pywebview/webview/platforms/gtk.py)）

`_get_web_context()` 以 `(private_mode, storage_path)` 为键缓存 `WebContext`（`_web_contexts`）——**同配置的窗口共享 cookie/cache/storage**，因「WebKit 不支持两个 context 指向同一存储目录」（[gtk.py:75-76](../../pywebview/webview/platforms/gtk.py) 注释）：

- `private_mode` → `WebContext.new_ephemeral()`（临时，不落盘）；
- 有 `storage_path` → `WebsiteDataManager` 逐目录建（cache/localstorage/indexeddb/websql/hsts/itp/serviceworkers/domcache 各一子目录），`WebContext.new_with_website_data_manager`；
- 否则 → `WebContext.get_default()`。

非私有模式下 cookie 持久化路径：`script_name` 取 `sys.argv[0]` 文件名，`python`/`python3`/`-c`/空则归一成 `pywebview`，落到 `~/.cache/<script>/`（[gtk.py:112-120](../../pywebview/webview/platforms/gtk.py)）。

## 3. `BrowserView` 与 `JSBridge`（[gtk.py:126-137](../../pywebview/webview/platforms/gtk.py)）

`JSBridge.call(func_name, param, value_id)` 是 JS→Python 入口：`param == 'undefined'` 归一 `None`，交 `js_bridge_call`（[gtk.py:134-137](../../pywebview/webview/platforms/gtk.py)）。注册经 `UserContentManager.register_script_message_handler('jsBridge')` + `connect('script-message-received', on_js_bridge_call)`（[gtk.py:238-240](../../pywebview/webview/platforms/gtk.py)）。

`__init__`（[gtk.py:139-332](../../pywebview/webview/platforms/gtk.py)）关键：

- 窗口 `ApplicationWindow(application=_app)`（须先 `setup_app` 建 `_app`），`native` 回指；`resizable` 决定 `set_size_request`（最小/固定尺寸）；`initial_x/y` 缺省则按 `Gdk.Display.get_monitor(0)` 几何居中。
- 背景色经 `CssProvider` 注入 `GtkWindow` 与 `ScrolledWindow`（[gtk.py:194-218](../../pywebview/webview/platforms/gtk.py)）；`window.menu` 在 GTK 不支持（仅 warning，[gtk.py:205-206](../../pywebview/webview/platforms/gtk.py)）。
- webview 包进 `ScrolledWindow`（`PolicyType.NEVER` 不显滚动条），`webview.set_opacity(0.0)` 先隐藏、`load_changed` 后淡入（[gtk.py:315](../../pywebview/webview/platforms/gtk.py)）。
- 证书：`cert` 在则 `web_context.allow_tls_certificate_for_host(cert, '127.0.0.1')`（[gtk.py:235-236](../../pywebview/webview/platforms/gtk.py)）；TLS 策略 `set_tls_errors_policy(IGNORE if IGNORE_SSL_ERRORS else FAIL)`（[gtk.py:256-262](../../pywebview/webview/platforms/gtk.py)）。
- WebKit 特性开关（[gtk.py:273-278](../../pywebview/webview/platforms/gtk.py)）：`enable_media_stream/mediasource/webaudio/webgl`、`javascript_can_access_clipboard`、`allow_file_access_from_file_urls`。
- `frameless` → `set_decorated(False)`；`easy_drag` 时连 `button-press/release` + 窗口 `motion-notify`（[gtk.py:280-286](../../pywebview/webview/platforms/gtk.py)）。
- `transparent` → 对窗/滚动窗/webview 三者 `configure_transparency`（[gtk.py:1327-1349](../../pywebview/webview/platforms/gtk.py)：`set_visual(get_rgba_visual())` + 全 `StateFlags` 背景置 `Gdk.RGBA(0,0,0,0)` + CSS `background-image:none`）；否则 webview 背景设成 `background_rgba`。
- `debug` 时 `enable_developer_extras` + `get_inspector().show()`；非 debug 连 `context-menu` 返回 `True` 禁右键（[gtk.py:303-309](../../pywebview/webview/platforms/gtk.py)）。

## 4. 事件与导航（[gtk.py:334-615](../../pywebview/webview/platforms/gtk.py)）

- `close_window`（[gtk.py:334-380](../../pywebview/webview/platforms/gtk.py)）：`closing` 事件 + `confirm_close`（`MessageDialog` 确认）+ `fire_quitting`；释放所有 `js_results` 与 `_pending_clears` 信号量；**disconnect 共享 web_context 的 download 处理器**（context 比窗活得久，重复 disconnect 有保护）。
- `on_js_bridge_call`（[gtk.py:419-439](../../pywebview/webview/platforms/gtk.py)）：`_pywebviewAlert` 走 `glib.idle_add(self._show_alert)`（一次一个 alert，防页面堆叠模态框），其余 `js_bridge_call`（来源 URL 取 `webview.get_uri()`）。
- `on_window_state_change`（[gtk.py:403-417](../../pywebview/webview/platforms/gtk.py)）：按 `changed_mask` 区分 `minimized`/`maximized`/`restored`（最小化的最大化窗去最小化后仍是最大化）。
- `on_response` / `on_request`（[gtk.py:456-488](../../pywebview/webview/platforms/gtk.py)）：`resource-load-started` 时若订了 `response_received` 就连 `notify::response`；`request_sent` 有订阅则同步 `Request.set`——**WebKitGTK 同步内联触发**（注释：与 WebView2 后端不同，handler 返回前 WebKitGTK 已发出请求，故非导航请求只能告警不能取消；handler 调同步窗口 API 会死锁，见 `evaluate_js` 主线程守卫）。
- `on_load_finish`（[gtk.py:490-499](../../pywebview/webview/platforms/gtk.py)）：`STARTED` 即 `_invalidate_js_api()`；`FINISHED` 时 `inject_pywebview(renderer, ...)`。
- **下载**（[gtk.py:501-533](../../pywebview/webview/platforms/gtk.py)）：`download-started`（web_context 级）须先判 `download.get_web_view() == self.webview`（context 共享，只处理本窗下载）；`ALLOW_DOWNLOADS` 否则 `cancel`；`decide-destination` 弹 SAVE 对话框，`set_allow_overwrite(True)` + `set_destination`。
- **导航双决策** `on_navigation`（[gtk.py:535-601](../../pywebview/webview/platforms/gtk.py)）：
  - `NavigationPolicyDecision`：`_blank` 按 `OPEN_EXTERNAL_LINKS_IN_BROWSER` 外链或本窗 `load_url`；有 `request_sent` 订阅时**在此（请求尚未发出）处理**——取消则 `decision.ignore()` + `_cancel_load`，改头则 `headers.replace/remove` 后 `load_request` 重载（注释：导航不告知 frame，只对 pywebview 自己加载的页面改头，避免 `load_request` 把 iframe 内容灌进整窗或丢 POST body）；
  - `ResponsePolicyDecision`：MIME 不支持则 `ALLOW_DOWNLOADS` 时 `decision.download()` 否则 `ignore()`，支持则 `decision.use()`。
- 拖拽 `on_drag_data`（[gtk.py:382-401](../../pywebview/webview/platforms/gtk.py)）：`drag-data-received` 文本按行解析 `file://`（`glib.filename_from_uri`）与绝对路径，塞 `_dnd_state['paths']`。

## 5. 几何/数据/JS（[gtk.py:617-889](../../pywebview/webview/platforms/gtk.py)）

- `resize`（[gtk.py:645-663](../../pywebview/webview/platforms/gtk.py)）用 `Gdk.Gravity`（8 方向）实现 `FixPoint` 锚定再 `window.resize`。
- `evaluate_js`（[gtk.py:811-856](../../pywebview/webview/platforms/gtk.py)）：`evaluate_javascript(..., callback)` 异步，结果 `evaluate_javascript_finish` → `_convert_js_value`（[gtk.py:876-889](../../pywebview/webview/platforms/gtk.py)：null/undefined→None，boolean→bool，number→double，string→str，object→`json.loads(to_json)`）；`js_results[uuid1]` 记信号量，`glib.idle_add` 触发，主线程 `_wait` 等，窗口已关闭则放弃。
- `get_cookies`（[gtk.py:781-799](../../pywebview/webview/platforms/gtk.py)）：`cookie_manager.get_cookies(uri, ...)` 按当前 URI 过滤，`to_set_cookie_header()` 建 cookie；`clear_cookies`（[gtk.py:762-779](../../pywebview/webview/platforms/gtk.py)）走 `website_data_manager.clear(COOKIES)`（能报完成，区别于 `delete_all_cookies` 无回调）。

## 6. 模块级 API（[gtk.py:918-1349](../../pywebview/webview/platforms/gtk.py)）

`setup_app`（[gtk.py:918-930](../../pywebview/webview/platforms/gtk.py)）建 `gtk.Application`（一次），有 `menu` 时 `create_menu`（`Gio.Menu` + `Gio.SimpleAction`，action 回调开独立 `Thread`，[gtk.py:1180-1225](../../pywebview/webview/platforms/gtk.py)）。`create_window`：`master` 走 `_app.connect('activate', ...)` + `_app.run()`（run 后 `_app=None`），子窗 `glib.idle_add(create)`。其余 `set_title`/`load_url`/`resize`/`move`/... 一律 `glib.idle_add` 排到主线程。

- `clear_data`（[gtk.py:1064-1117](../../pywebview/webview/platforms/gtk.py)）：按 `WebsiteData` 位组装 `WebsiteDataTypes`（`hasattr` 过滤旧 WebKitGTK 缺失项，如 `SERVICE_WORKER_REGISTRATIONS`），遍历所有窗的 `website_data_manager` 去重后逐个 `clear`，`pending` 计数归零才释放。
- `get_screens`（[gtk.py:1313-1324](../../pywebview/webview/platforms/gtk.py)）：`Gdk.Display` 逐 monitor 取 `get_geometry` + `get_scale_factor`。

## 7. 平台差异与排错锚点

| 现象 | 定位 |
|---|---|
| WebKit2 4.1 报 ValueError 回落 4.0 | [gtk.py:50-56](../../pywebview/webview/platforms/gtk.py) 系统只装了 4.0 + Soup 2.4 |
| 改头请求「不能取消非导航」 | [gtk.py:479-488](../../pywebview/webview/platforms/gtk.py) WebKitGTK 同步发请求，仅导航可取消 |
| 多窗共享 cookie 异常 | [gtk.py:75-77](../../pywebview/webview/platforms/gtk.py) 同 (private,storage) 共用一个 WebContext |
| 下载串到别的窗 | [gtk.py:501-503](../../pywebview/webview/platforms/gtk.py) `download.get_web_view()` 须等于本 webview |
| 透明窗口不生效 | [gtk.py:1327-1349](../../pywebview/webview/platforms/gtk.py) 须 `get_rgba_visual()` 支持（旧 Xorg 无 ARGB visual 会退黑） |
| 窗口菜单不支持 | [gtk.py:205-206](../../pywebview/webview/platforms/gtk.py) 仅 `__state['menu']` 全局菜单，per-window 告警 |
| `evaluate_js` 主线程死锁 | [gtk.py:850-853](../../pywebview/webview/platforms/gtk.py) `glib.idle_add` + 主线程 `_wait` 泵循环 |
