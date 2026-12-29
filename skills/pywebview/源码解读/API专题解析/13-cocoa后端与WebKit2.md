# 13 · macOS 后端与 WebKit2（Cocoa / WKWebView）

> 核心：[`platforms/cocoa.py`](../../pywebview/webview/platforms/cocoa.py)（2018 行，12 类 + 129 方法）。基于 PyObjC（`objc` / `AppKit` / `Foundation` / `WebKit`）驱动 **WKWebView**（WebKit2，独立渲染进程），`renderer = 'wkwebview'`（[cocoa.py:97](../../pywebview/webview/platforms/cocoa.py)）。本篇覆盖模块级初始化、主线程/信号量线程模型、`BrowserView` 的 9 个嵌套类（Delegate/JSBridge/WebKitHost）、`__init__` 构造全流程、模块级 API。官方文档对接见 [03-WebView2与AndroidWebView官方文档运用指南](../03-WebView2与AndroidWebView官方文档运用指南.md)（macOS 走 WebKit，非 WebView2；本篇对应「WebKit/Chromium 内核」通用行为）。

## 1. 平台分发（guilib.py macOS 分支）

`initialize(gui)` 在 `platform.system() == 'Darwin'` 下加载 `cocoa` 模块。Cocoa 后端的依赖是 PyObjC 的 `AppKit` / `Foundation` / `WebKit` / `Security` / `UniformTypeIdentifiers`（[cocoa.py:13-28](../../pywebview/webview/platforms/cocoa.py)），import 失败即该后端不可用。与 Windows 的「winforms → winui3」fallback 不同，macOS 只有 Cocoa 一条后端路径，无降级。

## 2. 模块级初始化（import 即副作用）

```python
bundle = AppKit.NSBundle.mainBundle()
info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
info['NSAppTransportSecurity'] = {'NSAllowsArbitraryLoads': Foundation.YES}
info['NSRequiresAquaSystemAppearance'] = Foundation.NO   # Enable dark mode support for Mojave
```

[cocoa.py:64-68](../../pywebview/webview/platforms/cocoa.py)：模块 import 时**直接改写主 Bundle 的 Info 字典**——`NSAllowsArbitraryLoads` 允许加载非 HTTPS 资源（本地 `http://127.0.0.1:5000` 开发服务器、`file://`），`NSRequiresAquaSystemAppearance = NO` 启用 Mojave+ 的深色模式。这是「让 Python 进程伪装成带 ATS 配置的 macOS App」的唯一途径，故 `Security` 也须在早期加载（[cocoa.py:16](../../pywebview/webview/platforms/cocoa.py) 注释：「loaded early so PyObjC returns SecTrustRef objects, not raw pointers」——导入时序影响 PyObjC 的 ObjC↔Python 类型映射）。

**单线程请求池**（[cocoa.py:70-81](../../pywebview/webview/platforms/cocoa.py)）：

```python
_request_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='pywebview-request')
atexit.register(_request_executor.shutdown, wait=False, cancel_futures=True)
```

`request_sent` handler 文档声明「在独立线程运行」。若在主线程（navigation-policy delegate）内联执行，handler 一旦调用同步窗口 API（如 `evaluate_js()`）就会死锁主 run loop；裸 `Thread` 每请求一个又会因资源密集页面生成无界 OS 线程。故用**有界单 worker 池**——它要分派「停止当前加载并重发导航」，必须按提交顺序处理（多 worker 会让后发导航的 handler 先完成、被更早的慢 handler 覆盖）。

**常量回退**（[cocoa.py:84-92](../../pywebview/webview/platforms/cocoa.py)）：`NSFullSizeContentViewWindowMask` / `NSWindowTitleHidden` 若 PyObjC 未包装则用裸值 `1 << 15` / `1` 兜底。

## 3. 线程模型：run loop 泵送 + 主线程调度

`_wait(semaphore)`（[cocoa.py:49-61](../../pywebview/webview/platforms/cocoa.py)）是 Cocoa 后端的**线程同步核心**：

```python
def _wait(semaphore):
    if not AppKit.NSThread.isMainThread():
        semaphore.acquire()      # 非主线程：直接阻塞
        return
    run_loop = AppKit.NSRunLoop.currentRunLoop()
    while not semaphore.acquire(blocking=False):
        run_loop.runMode_beforeDate_(
            AppKit.NSDefaultRunLoopMode, AppKit.NSDate.dateWithTimeIntervalSinceNow_(0.05)
        )
```

非主线程直接 `acquire()`；**主线程**则不能阻塞（阻塞即卡死 UI），而是在等待期间以 50ms 步进泵送 `NSDefaultRunLoopMode`，让「只能经主线程投递的结果」得以送达。`BrowserView._wait`（[cocoa.py:1026-1033](../../pywebview/webview/platforms/cocoa.py)）再套一层：把 semaphore 记进 `_pending_semaphores`，窗口一旦关闭（`_is_closed=True`）即放弃等待——防止「窗口已销毁、结果永不到达」导致主线程挂死。

所有跨线程到主线程的操作统一经 `AppHelper.callAfter(fn, *args)`（PyObjC）排入主 run loop；`AppHelper.installMachInterrupt()`（[cocoa.py:1002](../../pywebview/webview/platforms/cocoa.py)）使 `Ctrl+C` 能打断 `app.run()`。

## 4. `BrowserView` 嵌套类族

`BrowserView`（[cocoa.py:156-1719](../../pywebview/webview/platforms/cocoa.py)）持 `instances = {}`（uid → 实例）与共享 `app = NSApplication.sharedApplication()`。测试模式下 `setActivationPolicy_(1)`（Accessory，不抢占开发者焦点），否则 `0`（Regular，[cocoa.py:161](../../pywebview/webview/platforms/cocoa.py)）。`has_resource_load_delegate`（[cocoa.py:167-169](../../pywebview/webview/platforms/cocoa.py)）用 `instancesRespondToSelector_(_setResourceLoadDelegate:)` 探测私有 WebKit API（macOS 10.15+）是否可用——可用则挂 `ResourceLoadDelegate` 拿**每个资源**的响应，不可用则退回 `BrowserDelegate` 的导航响应回调。

### 4.1 `AppDelegate`（[cocoa.py:171-192](../../pywebview/webview/platforms/cocoa.py)）

- `applicationShouldTerminate_`：逐窗 `should_close()` 决定是否放行 App 终止；`len(instances) > 1` 时在此统一 `webview.events.quitting.set()`（`should_close` 只对最后一个窗发 quitting，故多窗时须在 App 终止钩子补发一次）。
- `application_openURLs_`：Finder `open` 或 App URL scheme 到达时是 **Apple Event 而非 argv**，拆 file/URL 调 `handle_open_request(files, urls)`。
- `applicationSupportsSecureRestorableState_` 返回 `YES`（macOS 12+ 的恢复状态提示）。

### 4.2 `WindowHost` / `WindowDelegate`（[cocoa.py:194-296](../../pywebview/webview/platforms/cocoa.py)）

`WindowHost(NSScreen 宿主 NSWindow)` 仅覆写 `canBecomeKeyWindow` → 返回 `self.focus`（`focus=False` 的窗不抢键窗）。`WindowDelegate` 处理窗生命周期事件并翻译成 pywebview `events`：

- `windowDidBecomeKey_`：窗口聚焦时若其 `menu` 与 `BrowserView.current_menu` 不同，**重建主菜单** `setMainMenu_`（macOS 菜单是 App 级而非窗级，故切窗要换菜单）。
- `windowShouldClose_` → `should_close(pywebview_window)`（走 `closing` 事件 + `confirm_close`）。
- `windowWillClose_`（[cocoa.py:214-253](../../pywebview/webview/platforms/cocoa.py)）：清理顺序严格——先 `setNavigationDelegate_(None)` / `setUIDelegate_(None)` / `_setResourceLoadDelegate_(None)`，再**移除 `userContentController` 上的强引用** `removeScriptMessageHandlerForName_('browserDelegate'/'jsBridge')`（否则 WKUserContentController 持强引用，窗/webview 无法释放），最后 `loadHTMLString_('')`（绕 WKWebView 释放后视频仍发声的 bug，注释引 StackOverflow 27410413）并 `removeFromSuperview`。`instances` 空则 `app.stop_` + `abortModal`。
- `windowDidResize_` / `DidMiniaturize_` / `Deminiaturize_` / `EnterFullScreen_` / `ExitFullScreen_` / `DidMove_`：分别触发 `resized` / `minimized` / （`maximized` 或 `restored`）/ `maximized` / `restored` / `moved`。`DidMove_` 把 AppKit 的 y 轴（自下而上）换算成 pywebview 的 y（自上而下）：`flipped_y = 主屏高 − origin.y − height`。`Deminiaturize_` 特判：不可缩放的 zoomed 窗 `maximize()` 是 resize 而非 zoom，其跟踪态可信，故 `isZoomed()` 或（非 resizable 且 `maximized`）才算 `maximized`，否则 `restored`。

### 4.3 `JSBridge`（[cocoa.py:298-320](../../pywebview/webview/platforms/cocoa.py)）

```python
def userContentController_didReceiveScriptMessage_(self, controller, message):
    if not message.frameInfo().isMainFrame():
        logger.warning('Rejected JS bridge call from a subframe'); return
    body = json.loads(message.body())
    if body['params'] is WebKit.WebUndefined.undefined():
        body['params'] = None
    ...
    js_bridge_call(self.window, body['funcName'], body['params'], body['id'], body.get('token',''), str(source_url))
```

JS→Python 入口经 `WKUserContentController.addScriptMessageHandler_name_(js_bridge, 'jsBridge')` 注册（[cocoa.py:912](../../pywebview/webview/platforms/cocoa.py)）。**只接受主框架消息**（subframe 拒绝，防跨 iframe 提权），`WebUndefined` 归一为 `None`，来源 URL 从 `message.frameInfo().request()` 取，最终汇入共享的 `js_bridge_call`（见 [05-expose与JS桥全链路](05-expose与JS桥全链路.md)、[06-safety三重令牌与来源校验](06-safety三重令牌与来源校验.md)）。

### 4.4 `DownloadDelegate`（[cocoa.py:322-355](../../pywebview/webview/platforms/cocoa.py)）

处理带 `download` 属性的链接：`download_decideDestinationUsingResponse_` 弹 `NSSavePanel`（默认 Downloads 目录），选定时把目标设为 `_staging_path()`（**隐藏旁路文件** `.uuid4.download`）——因 WKDownload 不覆盖已存在文件，故先下暂存、完成后再原子替换。`downloadDidFinish_` → `_finish_download`（[cocoa.py:111-131](../../pywebview/webview/platforms/cocoa.py)）：目标已存在用 `replaceItemAtURL_withItemAtURL_...`（原子替换，失败保留原文件），否则 `moveItemAtURL_toURL_`。delegate 在 WKDownload 中是弱引用，故 `retain()` 后每次回调 `self.release()` 配对（取消/失败都要 release，否则泄漏）。

### 4.5 `ResourceLoadDelegate`（[cocoa.py:357-369](../../pywebview/webview/platforms/cocoa.py)）

实现**私有** `_WKResourceLoadDelegate`（`@objc.typedSelector(b'v@:@@@')`）：`webView_resourceLoad_didReceiveResponse_` 在 `response_received` 有订阅且响应是 `NSHTTPURLResponse`（排除 `file:` / `data:` 的裸 NSURLResponse）时发 `Response(url, statusCode, headers)`。这是 macOS 拿全量响应（含子资源）的唯一途径，故受 `has_resource_load_delegate` 门控。

### 4.6 `BrowserDelegate`（[cocoa.py:371-640](../../pywebview/webview/platforms/cocoa.py)）

WKWebView 的 UIDelegate + NavigationDelegate，覆盖全部 JS 对话框、认证、导航策略、下载、加载完成注入：

| 方法 | 行为 |
|---|---|
| `runJavaScriptAlertPanelWithMessage_` | 激活 App + `NSAlert.runModal`，`handler()` 解锁 |
| `didReceiveAuthenticationChallenge_` | SSL 挑战：`IGNORE_SSL_ERRORS` 全放行，或 `_is_local_server_trust`（本地自签）；`NSURLCredential.credentialForTrust_` 交回 |
| `runJavaScriptConfirmPanel...` / `TextInputPanel...` | `display_confirmation_dialog` / `display_input_dialog`（localization 的 ok/cancel） |
| `runOpenPanelWithParameters_` | `<input type=file>` → `create_file_dialog(OPEN, ..., main_thread=True)`，回 `NSURL` 数组 |
| `createWebViewWithConfiguration_forNavigationAction_` | `_blank` 链接：`OPEN_EXTERNAL_LINKS_IN_BROWSER` 走 `open_external_url`，否则本窗 `loadRequest_`；返回 `nil` |
| `decidePolicyForNavigationAction_` | 导航决策（见下） |
| `navigationAction_didBecomeDownload_` | 把导航转成下载，`DownloadDelegate` 接管 |
| `decidePolicyForNavigationResponse_` | MIME 不可显示 → 下载（SavePanel + `NSURLSession.downloadTaskWithURL_` + `_save_session_download`）；`ALLOW_DOWNLOADS` 否则取消 |
| `didCommitNavigation_` | `window._invalidate_js_api()`（提交即换文档，桥接凭证作废） |
| `didFinishNavigation_` | 首次把 webview 加进 contentView（**加入 content_view 而非替换**，避免 Web Inspector 插进 frame view 破坏 titlebar），`inject_pywebview('cocoa', ...)`，debug 时开 Web Inspector |
| `userContentController_...`（print） | `print` 消息 → `print_webview` |

**导航决策的核心**（[cocoa.py:466-552](../../pywebview/webview/platforms/cocoa.py)）：

- `shouldPerformDownload()` → 按 `ALLOW_DOWNLOADS` 决定 `PolicyDownload` / `PolicyCancel`；
- **禁用 Delete 键后退**：`WKNavigationTypeBackForward` 且当前事件是 `NSKeyDown` keyCode 51（Delete）则取消；
- `request_sent` 有订阅且主框架且非 `about:blank` 且无 `X-Handled` 头时：在主线程**预先读全**请求字段（method/body/cookies/pipelining/mainDocumentURL/serviceType），交 `_request_executor` 异步 `dispatch_event`——handler 返回真（要改/取消）则 `AppHelper.callAfter` 取消 + `_cancel_load`；否则加 `X-Handled: true`（防重发循环），`apply_and_continue` 重建 `NSMutableURLRequest` 后 `loadRequest_` + `handler(PolicyCancel)`（即「取消原请求、发改头请求」）。**关键**：`loadRequest_` 必须主线程，`decisionHandler` 文档说可任意线程，但为原子性二者都放主线程。

### 4.7 `FileFilterChooser`（[cocoa.py:641-656](../../pywebview/webview/platforms/cocoa.py)）

`NSPopUpButton` 作为 `NSOpenPanel` 的 accessory view，多文件类型时让用户切选，`onChange_` 同步 `setAllowedFileTypes_`。

### 4.8 `WebKitHost`（`WKWebView` 子类，[cocoa.py:658-785](../../pywebview/webview/platforms/cocoa.py)）

- `performDragOperation_`：`_dnd_state['num_listeners'] > 0` 时读 pasteboard 的 `NSURL`（fileURLs only），解析成 `(文件名, 路径)` 塞进 `_dnd_state['paths']`（供 Python 侧 `element.on('drop')` 取本地路径）。
- `addSubview_`：WebKitHost 是 flipped view，加子视图时 **y 轴翻转回**（`flipped_y = self.frame().height − (event.origin.y + event.height)`）。
- `mouseDown_/mouseDragged_`：`frameless + easy_drag` 时按屏坐标差 `SetWindowPos` 移动窗（`mouseLocationOutsideOfEventStream()` 拿真实光标）；`Ctrl+drag` 在 debug 下走原生拖拽。`mouseDragged_` 还做**越屏回弹**（拖出上缘则甩到下缘）。
- `willOpenMenu_withEvent_`：非 debug 清空右键菜单。
- `keyDown_`：Cmd 快捷键转发到 firstResponder——`x/c/v/a/z`（cut/copy/paste/selectAll/undo）、`q`（`app.stop_`）、`w`（`performClose_`）。这是 Cocoa 后端**唯一**实现 Cmd 快捷键的地方（Windows/GTK/Qt 无此逻辑）。

## 5. `__init__` 构造全流程（[cocoa.py:787-984](../../pywebview/webview/platforms/cocoa.py)）

1. 记入 `instances`，拷贝 `window` 的状态字段（events/hidden/minimized/maximized/screen...）。
2. **窗口 mask**（[cocoa.py:814-835](../../pywebview/webview/platforms/cocoa.py)）：基础 `Titled|Closable|Miniaturizable`；`resizable` 加 `Resizable`；`frameless` 加 `NSFullSizeContentViewWindowMask | NSTexturedBackgroundWindowMask`。`WindowHost` 创建后 `setReleasedWhenClosed_(False)`（不随 close 释放，防悬垂）。
3. **WKWebViewConfiguration**（[cocoa.py:850-872](../../pywebview/webview/platforms/cocoa.py)）：`WebKitHost`（WKWebView 子类）挂窗；`_browserDelegate` / `_windowDelegate` 分别设 UIDelegate/NavigationDelegate/WindowDelegate；`has_resource_load_delegate` 时挂 `ResourceLoadDelegate`（WebKit 弱引用，须在 Python 侧 `self._resourceLoadDelegate` 持引用，[cocoa.py:866-868](../../pywebview/webview/platforms/cocoa.py)）。
4. **JS 桥**：`addScriptMessageHandler_name_(browserDelegate, 'browserDelegate')`（print 等），再 `addScriptMessageHandler_name_(js_bridge, 'jsBridge')`（API 调用，[cocoa.py:911-912](../../pywebview/webview/platforms/cocoa.py)）。
5. **数据域**（[cocoa.py:874-897](../../pywebview/webview/platforms/cocoa.py)）：默认 `WKWebsiteDataStore.defaultDataStore()`；`private_mode` 时 `removeDataOfTypes_` 清全部——**只在首个窗清**（`len(instances)==1`，注释：Windows 共享 datastore，后续窗清会登出已开窗口）。
6. **偏好**（[cocoa.py:899-916](../../pywebview/webview/platforms/cocoa.py)）：`backspaceKeyNavigationEnabled=False`（Mojave 前不存在则 `KeyError` 吞掉）、`allowFileAccessFromFileURLs`、debug 时 `developerExtrasEnabled=True`；`user_agent` 设 `setCustomUserAgent_`。
7. **定位/居中**（[cocoa.py:918-925](../../pywebview/webview/platforms/cocoa.py)）：`initial_x/y` 相对目标屏，`move` 要绝对坐标，故 `screen_top = 主屏高 − screen.origin.y − screen.height` 换算。
8. **透明/毛玻璃**（[cocoa.py:927-950](../../pywebview/webview/platforms/cocoa.py)）：`transparent` → 窗 `setOpaque_(False)`/`setHasShadow_(False)`/背景 `nscolor_from_hex(..., 0)`，webview `setValue_forKey_(False, 'drawsBackground')`（`drawsBackground` 未废弃，区别于 `drawsTransparentBackground`）；`vibrancy` → 在 webview 下垫一层 `NSVisualEffectView`（`BehindWindow` 混合模式）。
9. **frameless 装饰**（[cocoa.py:952-966](../../pywebview/webview/platforms/cocoa.py)）：`setTitlebarAppearsTransparent_(True)` / `setTitleVisibility_(Hidden)` / 隐藏三个标准按钮；非 frameless 则把 titlebar 背景锁成 `windowBackgroundColor`（不随窗色变）。
10. `on_top` → `setLevel_(NSStatusWindowLevel)`；`events.before_show.set()`；按 `real_url`/`html`/`DEFAULT_HTML` 载入；`fullscreen` 则 `toggle_fullscreen()`。

**`toggle_fullscreen`**（[cocoa.py:1038-1049](../../pywebview/webview/platforms/cocoa.py)）用 `NSWindowCollectionBehavior` 位：全屏 `1 << 7`（FullScreenPrimary）、退出 `1 << 2`（Managed），再 `toggleFullScreen_`。

## 6. 模块级 API（[cocoa.py:1740-2018](../../pywebview/webview/platforms/cocoa.py)）

`window.py` 的 `self.gui.xxx(...)` 调到这里。macOS 的几乎所有几何/导航操作都包在 `AppHelper.callAfter(...)` 里排到主线程（`resize`/`move`/`set_on_top`/`show`/`hide`...）。要点：

- `create_window`（[cocoa.py:1758-1768](../../pywebview/webview/platforms/cocoa.py)）：`master` 窗直接 `create()`（主线程，`main_thread().pydev_do_not_trace = True` 修 VS Code 调试挂起），子窗 `AppHelper.callAfter(create)`。
- `clear_data`（[cocoa.py:1898-1940](../../pywebview/webview/platforms/cocoa.py)）：按 `WebsiteData` 位组装 `WKWebsiteDataType*` 名，**`hasattr` 过滤旧 macOS 缺失的类型**；`i._wait`（窗口关闭即放弃）。
- `get_position`/`get_size`（[cocoa.py:1955-1998](../../pywebview/webview/platforms/cocoa.py)）：先在调用线程直接试读（主线程同步成功则免排程），失败才 `callAfter + _wait`。
- `get_screens`（[cocoa.py:2001-2013](../../pywebview/webview/platforms/cocoa.py)）：`NSScreen.screens()` → `Screen(x, y, w, h, frame, backingScaleFactor)`。
- `add_tls_cert`：`set_local_tls_cert`（在 `didReceiveAuthenticationChallenge_` 检查）。

## 7. 平台差异与排错锚点

| 现象 | 定位 |
|---|---|
| 本地 `http://127.0.0.1` 不加载 | [cocoa.py:64-68](../../pywebview/webview/platforms/cocoa.py) `NSAllowsArbitraryLoads` 未生效（Bundle 被冻结） |
| subframe 的 JS API 调用被拒 | [cocoa.py:304-307](../../pywebview/webview/platforms/cocoa.py) `isMainFrame()` 校验 |
| 窗口关闭后内存不释放 | [cocoa.py:224-229](../../pywebview/webview/platforms/cocoa.py) 须移除 `scriptMessageHandler` 强引用 |
| 多窗 quitting 不触发 | [cocoa.py:174-182](../../pywebview/webview/platforms/cocoa.py) `applicationShouldTerminate_` 统一补发 |
| 下载覆盖已有文件失败 | [cocoa.py:111-131](../../pywebview/webview/platforms/cocoa.py) staging + `replaceItemAtURL` 原子替换 |
| `request_sent` 改头后重发循环 | [cocoa.py:525](../../pywebview/webview/platforms/cocoa.py) `X-Handled: true` 标记防重 |
| 视频释放后仍发声 | [cocoa.py:242](../../pywebview/webview/platforms/cocoa.py) 关闭前 `loadHTMLString_('')` |
| 旧 macOS 文件类型选择无效 | [cocoa.py:1272-1300](../../pywebview/webview/platforms/cocoa.py) `UniformTypeIdentifiers` 不可用时回落 `setAllowedFileTypes_` |
