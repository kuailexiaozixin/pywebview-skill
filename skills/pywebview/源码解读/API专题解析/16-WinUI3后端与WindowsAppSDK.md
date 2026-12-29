# 16 · WinUI 3 后端与 Windows App SDK（WinUI3EdgeChrome）

> 核心：[`platforms/winui3.py`](../../pywebview/webview/platforms/winui3.py)（2257 行，5 类 + 123 方法）。基于 `winrt`（Windows App SDK / WinUI 3 + WinRT 投影）驱动 **WebView2**（`Microsoft.Web.WebView2` XAML 控件），`renderer = 'winui3'`（[winui3.py:147](../../pywebview/webview/platforms/winui3.py)）。与 [10-Windows后端与WebView2](10-Windows后端与WebView2.md) 的 `WinFormsEdgeChrome`（pythonnet/.NET）**共享 `WebView2Core` 基类与 `webview2core.py` 逻辑**，但宿主换成 WinUI 的 `Window` + `AppWindow` + presenter，信使走 XAML 的 `WebView2` 控件事件。本篇覆盖 dispatcher/WinRT 异步模型、`WinUI3EdgeChrome`、`BrowserForm` 构造与 DPI、`App` 生命周期与私有模式清理。

## 1. 与 Windows/WebView2 篇的关系

`WinUI3EdgeChrome(WebView2Core)`（[winui3.py:342](../../pywebview/webview/platforms/winui3.py)）复用 [10 篇 §3.2](10-Windows后端与WebView2.md) 的 `webview2core.py` 共享层（`_route_script_message` / `_compute_request_header_diff` / `_fire_response_event` / `_should_allow_download` / `clear_user_data`）。差异集中在：宿主（WinUI `Window`/`AppWindow` 而非 WinForms `Form`）、信使（XAML `WebView2` 控件事件而非 WinForms 控件）、异步（WinRT `IAsyncAction`/`IAsyncOperation` + `dispatcher_queue` 而非 .NET `Task` + `SynchronizationContext`）。`setup_app` 时须 `gui='winui3'`（guilib 默认不加载，避免 WinAppSDK 依赖）。

**私有浏览器登记**（[winui3.py:149-152](../../pywebview/webview/platforms/winui3.py)）：`_private_browsers` 记录本进程用私有 session 的 WebView2——cookie 可能从上次运行残留，**只在首个浏览器启动时删**（不在另一个启动时删，否则会登出已开窗口）。

## 2. 线程模型：dispatcher_queue + Future 守卫

WinUI 的 UI 操作必须跑在 `Window.dispatcher_queue` 的 UI 线程。三件套：

- `_enqueue(q, cb)`（[winui3.py:157-167](../../pywebview/webview/platforms/winui3.py)）：`try_enqueue`，失败（UI 线程正关闭）记 error 返回 `False`，调用方视为终止态释放等待者。
- `_guard_future_callback(cb, fut)`（[winui3.py:170-180](../../pywebview/webview/platforms/winui3.py)）：包一层 try，`cb` 抛的异常转给等待的 `Future`（`set_exception`），避免 dispatcher 回调里静默吞掉。
- `_run_dispatched(q, cb, fut, may_complete_synchronously)`（[winui3.py:183-242](../../pywebview/webview/platforms/winui3.py)）：核心。若调用线程**已有 dispatcher 访问权**（如在 XAML 事件回调里）且操作是异步的（`ContentDialog.show_async` / WinRT picker `*_async`，只有稍后在 `.completed` 回调里才 resolve），直接 enqueue 再阻塞同一线程会**死锁**（无人 pump 队列）——故默认 `may_complete_synchronously=False` 时**在调 callback 前就 raise**（不启动，避免「弹窗显示在屏幕上但调用方已拿到异常」）；仅当 callback 已知会同步 resolve（如 Win32 `IFileDialog` 自己 pump 模态循环）才内联跑。后台线程则正常 enqueue + `wait([future])`。

## 3. `WinUI3EdgeChrome`（[winui3.py:342-874](../../pywebview/webview/platforms/winui3.py)）

`__init__` 取 XAML 里的 `WebView2` 控件（`form.content.as_(Grid).find_name('webview')`）、`get_window_from_window_id` 拿 `HWND`（拖拽用）。**环境创建走异步**（[winui3.py:383-438](../../pywebview/webview/platforms/winui3.py)）：`CoreWebView2EnvironmentOptions`（`additional_browser_arguments` = `_build_browser_args`，与 10 篇 §3.4 同）+ `create_with_options_async(runtime_path, cache_dir)` → `ensure_core_webview2_async`；**master 窗失败 ` _fail_main_window_creation`（置全局错误 + `Application.exit`），子窗失败 `_fail_child_window_creation`（只关该窗，不拖垮整 App）**。`transparent` 在 WinUI3 不支持（引 microsoft-ui-xaml #2992/#6527，[winui3.py:363-366](../../pywebview/webview/platforms/winui3.py)）。

| 方法 | 要点 |
|---|---|
| `evaluate_js`（[440-513](../../pywebview/webview/platforms/winui3.py)） | `execute_script_async` + `dispatcher_queue`；`_js_result_semaphores` 集合（`Lock` 保护）供 `release_pending_js_results` 在关窗时全释放；UI 线程回调里同步 `evaluate_js`（要结果）会死锁 → **在启动脚本前就 raise**（不启动，防副作用双跑），`run_js`（fire-and-forget）则安全启动 |
| `get_cookies`（[554-621](../../pywebview/webview/platforms/winui3.py)） | `cookie_manager.get_cookies_async`；WinRT 投影 `same_site` 为裸 int，`CoreWebView2CookieSameSiteKind(c.same_site)` 归一取 `.name.lower()`；`None` 是显式 `SameSite=None` 策略（映射字符串 `'none'` 而非 Python None，否则 `create_cookie` 会剥掉策略）；`_format_cookie_expiry` 把 WinRT 的裸 double 转 HTTP-date（`is_session` 为权威标志） |
| `load_html`/`load_url`（[623-643](../../pywebview/webview/platforms/winui3.py)） | 未就绪先存 `_pending_load`，`on_webview_ready` 再发；`navigate_to_string` / `navigate`（注释：设控件 `source` 只在首次 `start()` 有效，故直接操作 `core_webview2`） |
| `on_certificate_error`（[645-651](../../pywebview/webview/platforms/winui3.py)） | `_allow_certificate`（基类）过则 `ALWAYS_ALLOW` |
| `_show_alert`（[653-674](../../pywebview/webview/platforms/winui3.py)） | `ContentDialog.show_async`，`xaml_root` 绑到 webview |
| `_extract_dropped_files`（[676-684](../../pywebview/webview/platforms/winui3.py)） | `postMessageWithAdditionalObjects` 的 `CoreWebView2File` 对象 `as_()` 取 `.path` |
| `_apply_settings`（[686-698](../../pywebview/webview/platforms/winui3.py)） | 调试门控 `are_dev_tools_enabled`/`are_browser_accelerator_keys_enabled`/`are_default_context_menus_enabled`；`is_swipe_navigation_enabled=False`、`is_zoom_control_enabled=True`；`user_agent` |
| `on_webview_ready`（[727-772](../../pywebview/webview/platforms/winui3.py)） | 挂 `SourceChanged`/`NewWindowRequested`/`WebResourceRequested`（filter `*` ALL context）/`WebResourceResponseReceived`/（可选）`ServerCertificateError`/`DownloadStarting`；`_apply_settings`；private 首窗删全部 cookie；发 `_pending_load` 或 `_get_initial_load`；debug 开 DevTools 窗 |
| `on_download_starting`（[774-813](../../pywebview/webview/platforms/winui3.py)） | `args.cancel=True` 默认取消，`FileSavePicker`（`initialize_with_window(picker, hwnd)` + `DOWNLOADS`）选定后 `set_path` + `cancel=False`，经 `get_deferral` 异步完成 |
| `on_web_resource_request`（[824-861](../../pywebview/webview/platforms/winui3.py)） | 有 `request_sent` 订阅则 `get_deferral`，后台 `dispatch_event` 算 `_compute_request_header_diff`，回 dispatcher `apply_header_diff`（`CANCEL_REQUEST` → 204 空响应；有 diff → `set_header`/`remove_header`） |
| `on_navigation_start/completed`（[863-873](../../pywebview/webview/platforms/winui3.py)） | start → `_invalidate_js_api`；completed → `get_current_url` 取 `core_webview2.source`（字符串）+ `inject_pywebview` |

## 4. `BrowserView.BrowserForm`（[winui3.py:905-1528](../../pywebview/webview/platforms/winui3.py)）

XAML 根（`_WINDOW_XAML`，[winui3.py:876-892](../../pywebview/webview/platforms/winui3.py)）：两行 `Grid`，`MenuBar`（默认 collapsed）+ `WebView2`（`AllowDrop`）。

**`__init__` 失败清理**（[winui3.py:906-925](../../pywebview/webview/platforms/winui3.py)）：`_construct` 中途抛异常时，`BrowserForm` 实例会被丢弃（Python 丢弃部分构造对象），但已建的**原生 WinRT Window 仍活着**——须 `contextlib.suppress` 里 `_closing_confirmed=True` + `window.close()` 再 raise，否则原生窗与回调永久泄漏。

**DPI 双尺度**（[winui3.py:941-1016](../../pywebview/webview/platforms/winui3.py)）：构造期窗口尚未落位，`self._scale`（读本窗当前 AppWindow 物理位）无意义，先用 `_primary_monitor_scale()`（`DisplayArea.primary.outer_bounds` 直查 OS 主显示器，[winui3.py:262-275](../../pywebview/webview/platforms/winui3.py)）作初值 resize；落位后再 `DisplayArea.get_from_window_id(NEAREST)` 取实际所在显示器真实 scale，若与假设不符则重 resize + 重居中。**位置类坐标**（`move`/`get_position`/`moved` 事件）一律用**主显示器 scale**（桌面级统一坐标，与 `get_screens()` 的 origin 同空间），**尺寸类**（`resize`/`get_size`）用本窗所在显示器 `self._scale`——注释反复强调混用二者正是混合 DPI 下 cross-monitor 移动与 get_position 不一致的根因。

**frameless 修复**（[winui3.py:1057-1069](../../pywebview/webview/platforms/winui3.py)）：`set_border_and_title_bar(False, False)` 会加 `WS_EX_TOOLWINDOW`/去 `WS_EX_APPWINDOW`，导致 Appium/WinAppDriver 枚举跳过该窗——故显式 `SetWindowLongW` 恢复 `WS_EX_APPWINDOW`、去 `WS_EX_TOOLWINDOW`。

**鼠标钩子最后装**（[winui3.py:1091-1109](../../pywebview/webview/platforms/winui3.py)）：`install_mouse_hook`（win32 的 `WH_MOUSE_LL`）解决 WinUI XAML 吞 `WM_MOUSEWHEEL`（XAML 层先于 WebView2 吃掉滚轮）——钩子拦截滚轮直接 post 到 WebView2 的 `Chrome_WidgetWin_0` 输入 HWND，兼做 frameless 拖拽。必须**构造全部成功后**才装（早装则后续步骤抛异常会留下活跃钩子但无注册实例，ctypes 回调被 GC 后 Windows 仍可能调用已释放回调）；返回的引用须保持存活防 GC。

**presenter**（[winui3.py:1018-1021](../../pywebview/webview/platforms/winui3.py)）：`OverlappedPresenter`（`is_resizable`/`is_always_on_top`）+ `FullScreenPresenter`，`toggle_fullscreen` 切 `app_window.set_presenter`。`on_changed`（[winui3.py:1280-1310](../../pywebview/webview/platforms/winui3.py)）按 `OverlappedPresenterState` 发 `maximized/minimized/restored`，并按 `min_size × _scale` 钳制。

`invoke_on_ui_thread` 装饰器（[winui3.py:1327-1357](../../pywebview/webview/platforms/winui3.py)）：有 dispatcher 权则内联，否则 `Event` + `_enqueue` + `wait` 同步取结果/异常。`set_title`/`clear_data`/`get_cookies`/`load_*`/`show`/`hide`/`resize`/`move`/`maximize`/`minimize`/`restore`/`close` 全带此装饰器。

**关闭**（[winui3.py:1212-1271](../../pywebview/webview/platforms/winui3.py)）：`on_closing` → `_begin_close`（`closing` 事件 + `confirm_close`，WinUI3 无法禁用关闭按钮，故 `closing += disable_close` 临时拦截直到对话框关闭）；`Window.close()` 不触发 `AppWindow.Closing`，故 `close()` 也走 `_begin_close`。

## 5. `App` 生命周期（[winui3.py:1530-1770](../../pywebview/webview/platforms/winui3.py)）

- `setup_app`（[winui3.py:1614-1639](../../pywebview/webview/platforms/winui3.py)）：`SetProcessDPIAware()`（**System-DPI-aware**；注释：per-monitor-v2 上下文 `-4` 与 pywinrt 自身 DPI 初始化冲突）+ `init_apartment(SINGLE_THREADED)` + `initialize(ON_NO_MATCH_SHOW_UI)`（动态依赖 bootstrap 拉 WinAppSDK），`ExitStack` 注册反注册，`atexit` 兜底。
- `init_storage`（[winui3.py:1586-1607](../../pywebview/webview/platforms/winui3.py)）：非私有或设了 `storage_path` 时，`ApplicationData.get_default()`（有包标识才成功）取 `shared_local_path`，否则 `APPDATA`，落 `<data>/pywebview`；私有模式用 `TemporaryDirectory(ignore_cleanup_errors=True)` + `atexit` 清理。
- `create_window` master（[winui3.py:1681-1733](../../pywebview/webview/platforms/winui3.py)）：`init_storage` 后 `Application.start(init_app)`；`init_app` 建 `App(Application, IXamlMetadataProvider)`，`_on_launched` 先 `resources.merged_dictionaries.append(XamlControlsResources())`（**否则建菜单时崩**）再 `create()`，同步异常走 `_fail_main_window_creation`。`finally` 里 join `_private_cleanup_thread`（私有模式关窗后台 `clear_user_data`，注释：`Application.start()` 可能在清理完成前返回，须 join 让调用方不抢跑/进程不提前退出）+ `instances.clear` + `_close_app_runtime`。
- 子窗（[winui3.py:1734-1769](../../pywebview/webview/platforms/winui3.py)）：`_wait_for_main_window()`（master 失败则 raise）后取任一实例的 dispatcher `create_guarded` enqueue——失败则关已注册窗或清 `windows` + 置 `closed`/`before_show`/`shown`（不让子窗卡死等待者）。

## 6. 模块级 API（[winui3.py:1772-2257](../../pywebview/webview/platforms/winui3.py)）

`create_confirmation_dialog` 用 `_run_dispatched`（ContentDialog 异步，[winui3.py:1779-1811](../../pywebview/webview/platforms/winui3.py)）。文件对话框走 WinRT picker（`FileOpenPicker`/`FileSavePicker`/`FolderPicker`）+ `initialize_with_window(picker, hwnd)`；`allow_multiple` 的文件夹选择与带初始目录回落到 win32 的 `pick_folders_win32`/`IFileOpenDialog`（`FolderPicker` 无多选/无初始目录 API，[winui3.py:1814-1870](../../pywebview/webview/platforms/winui3.py)）。`get_screens`/`get_position` 按前述双尺度转换。

**`_png_to_ico`**（[winui3.py:278-339](../../pywebview/webview/platforms/winui3.py)）：`AppWindow.set_icon` 只收 `.ico`，但公开 API（examples/icon.py）传 `.png`——把 PNG 裸字节包进最小 `.ico` 容器（ICONDIR + ICONDIRENTRY 头 + 原 PNG 数据，Vista 起 .ico 支持 PNG 压缩图），>256×256 无有效编码则回落默认图标；临时文件 `atexit` 清理。

## 7. 平台差异与排错锚点

| 现象 | 定位 |
|---|---|
| 透明窗口无效 | [winui3.py:363-366](../../pywebview/webview/platforms/winui3.py) WinUI3 不支持（microsoft-ui-xaml #2992/#6527） |
| `evaluate_js` 在 XAML 回调里死锁 | [winui3.py:485-504](../../pywebview/webview/platforms/winui3.py) UI 线程同步取结果前 raise |
| 子窗创建卡死整 App | [winui3.py:387-432](../../pywebview/webview/platforms/winui3.py) 子窗失败 `_fail_child_window_creation` 不 exit |
| 跨屏移动位置错 | [winui3.py:262-275](../../pywebview/webview/platforms/winui3.py) 位置类须用主屏 scale，非本窗 scale |
| 滚轮失效 | [winui3.py:1091-1109](../../pywebview/webview/platforms/winui3.py) `install_mouse_hook` 补发 `WM_MOUSEWHEEL` 到 WebView2 |
| frameless 窗被自动化工具跳过 | [winui3.py:1059-1066](../../pywebview/webview/platforms/winui3.py) 恢复 `WS_EX_APPWINDOW` |
| 建菜单崩 | [winui3.py:1690-1693](../../pywebview/webview/platforms/winui3.py) 须先 `XamlControlsResources` |
| 私有模式 cookie 残留 | [winui3.py:750-754](../../pywebview/webview/platforms/winui3.py) 仅首窗 `delete_all_cookies` |
| PNG 图标不显示 | [winui3.py:278-339](../../pywebview/webview/platforms/winui3.py) 须转 `.ico`，>256 回落默认 |
