# 内置 Playwright 自指自动化宿主（Playwright 套 pywebview 壳 + 打包分发）

> 本篇是解读文档集里**唯一跨三技能（pywebview / browser-automation / pyinstaller）的深度专题**，回答一个定向问题：把 Playwright 套进 pywebview 壳、用 PyInstaller + Inno Setup 打包后，应用内置的 Playwright 能否自动化宿主自身？结论：**能，已实测通过**。通道是 CDP（不是 WebView2 COM），因此不受 STA 线程约束；关键约束是宿主须显式开 CDP 端口、Playwright 走 `ws://` 端点且不需要浏览器二进制。
> 源码级依据：pywebview `webview/settings.py`（`REMOTE_DEBUGGING_PORT` 默认 None）、`webview/platforms/webview2core.py:77-78`（`_build_browser_args` 透传 `--remote-debugging-port=`）、`webview/platforms/qt.py:1220-1223`；WebView2 官方 `docs/Microsoft Edge WebView2 Runtime/concepts/threading-model.md`（COM/STA 约束）、`how-to/playwright.md`。

## 一、问题拆解：三个必须分开的物理问题

"内置 Playwright 自动化宿主自身"不能笼统回答，要拆成三个独立问题：

1. **通道**：Playwright 驱动 WebView 靠什么协议？靠 WebView2 COM 则受 STA 限制（必须 UI 线程、跨线程挂）；靠 CDP over WebSocket 则是普通 socket、任何线程可用。
2. **端点**：应用进程内能否拿到自己 WebView 的 CDP 端点？必须宿主显式开端口，否则无端点。
3. **打包**：Playwright 进 onedir 后，`connect_over_cdp` 要不要随包带浏览器二进制？这决定安装包体积与可行性。

## 二、通道可行性：CDP 而非 COM（源码级）

WebView2 官方线程模型明确：控件基于 COM、必须在带消息泵的 STA UI 线程创建，"从其它线程使用 WebView2 不安全"。但这约束的是 **CoreWebView2 COM 对象**（`ExecuteScriptAsync` 等）。

Playwright 的 `connect_over_cdp` **完全不走 COM**：它连 WebView2 渲染器暴露的 CDP WebSocket（`ws://localhost:<port>/devtools/page/<id>`），发 JSON-RPC（`Runtime.evaluate`/`Page.captureScreenshot`/`Browser.getWindowForTarget`）。这是 socket 通信，与 UI 线程/STA/消息泵无关。所以应用进程开后台线程跑 Playwright 是安全的。

对比 pywebview 自身的 `window.evaluate_js`：它走 COM/UI 线程（`edgechromium.wait()` 在 UI 线程泵消息），跨线程同步调用有互等风险；目标应用 `smoke.py` 注释即写明"本 pywebview 版本跨线程 evaluate_js 会挂起"。**自指自动化的正确通道是 CDP，不是 evaluate_js，也不是 COM**——这是本篇最核心的结论。

### 实测证据（2026-12-21）

以 `D:\WebView Browser\PyWebView Browser`（pywebview 6.2.1 + WebView2 159 + Playwright 1.66.1）为对象，外部注入 `webview.settings['REMOTE_DEBUGGING_PORT']=9222` 起窗后：

- 进程内线程跑 Playwright `connect_over_cdp('ws://localhost:9222/...')`：`in_process=true, connected=true, readback=SELF-OK, screenshot=3.7MB, success=true`（向宿主页面写 `data-inproc-pw=SELF-OK` 并读回）。
- 纯 websocket 等价验证：`endpoint_ready=true, self_write_attr=YES, readback_attr=YES, window_id 可读`。
- **结论**：CDP 通道自指完全可行。

## 三、端点可行性：让宿主开 CDP 端口（源码级）

`webview/settings.py` 定义 `REMOTE_DEBUGGING_PORT`（默认 None），`webview2core.py:_build_browser_args()`（`webview/platforms/webview2core.py` 约 77-78 行）在环境创建时读取它并拼 `--remote-debugging-port=`；`qt.py` 同理。所以只需在 `webview.start()` 前设置：

```python
import webview
webview.settings['REMOTE_DEBUGGING_PORT'] = 9222   # 改已有键（settings 字典有校验，不能赋新键）
```

### Origin：两套互斥方案（实测裁定）

CDP WebSocket 握手带 `Origin` 会被 WebView2 校验并返回 403（body：`Rejected an incoming WebSocket connection from the ... origin. Use --remote-allow-origins=*`）。实测：

- **方案 A·不带 Origin（自指首选）**：Playwright `connect_over_cdp` 自动处理 Origin；Node 原生 WebSocket 直接 `new WebSocket(ws)`；Python `websocket-client` 用 `suppress_origin=True`。未放行 flag 时 Node cdp.mjs 与 Python Playwright 均连上。
- **方案 B·放行来源**：环境创建前设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-allow-origins=*'`，之后带任何 Origin 都 OK。pywebview-mcp 的截图通道选此路线（它主动带 Origin）。未放行 flag 时，Python `websocket-client` 即使不传 header 也自动补 Origin 而 403——这是它必须放行 flag 的原因。
- 两篇相关文档曾各说一套，实测证明**都对、但适用条件不同**：取决于客户端库是否自动补 Origin。

### 端点 host 的坑（实测）

本机 WebView2 159：`http://127.0.0.1:9222/json/version` → **404**，`localhost`/`[::1]` → 200，`webSocketDebuggerUrl` 给 `ws://localhost:9222/...`。自指代码用 `localhost` 或直接用返回的 `webSocketDebuggerUrl`，别写死 127.0.0.1。

## 四、打包可行性：Playwright 进 onedir 不用带浏览器（实测）

`PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 uv pip install playwright` 装包（确认无浏览器二进制）后，直接 `connect_over_cdp('ws://localhost:9222/...')` 成功（title 可读、注入读回 SELF-OK、截图 3.7MB）。**结论**：`connect_over_cdp` 只需 Playwright Python 包 + 自带 node driver（`playwright/driver/package/`），**不需要 chromium/firefox/webkit 二进制**。

PyInstaller onedir spec 要点（对齐 pyinstaller 技能"onedir 为默认、唯一交付物是 Inno Setup 安装包"）：

```python
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
hiddenimports = ['clr', 'webview.platforms.winforms', 'webview.platforms.edgechromium',
                 'playwright', 'playwright.sync_api'] + collect_submodules('playwright')
datas = collect_data_files('webview') + collect_data_files('playwright')  # 含 driver/node
excludes = ['webview.platforms.qt', 'webview.platforms.gtk', 'webview.platforms.cocoa',
            'webview.platforms.cef', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'tkinter']
# Analysis → PYZ → EXE(console=False, upx=False) → COLLECT
```

- `collect_data_files('playwright')` 收进 `driver/node.exe` + `driver/package/`，是 `connect_over_cdp` 能跑的前提。
- **不要** `--collect-all playwright` 连浏览器目录一起收（数百 MB、用不到）。
- 排除非 Windows 后端与无关 GUI 框架（同目标应用既有 spec）。
- Inno Setup 收整目录（含 `_internal/` 里的 driver），安装位置用户自定义、不默认 Program Files。

## 五、实施工作流（按顺序）

1. 建环境：`uv venv` + `uv pip install pywebview>=6.0 playwright`（设 `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`）。
2. 宿主开端口：`webview.start()` 前设 `REMOTE_DEBUGGING_PORT`；自指场景用方案 A 不动 Origin 开关。
3. 内置驱动入口：`webview.start(func=driver, args=(...))` 的 `func` 即应用进程内并发逻辑，或自起 daemon 线程；其中 `sync_playwright()` → `connect_over_cdp(ws_url)` → `b.contexts[0].pages[0]` → 标准 locator/evaluate/screenshot 操作宿主页面。
4. 多维就绪：连上后等 DOM complete + 有内容 + UI idle（实测"连上时 title 为空"即未就绪），参考 pywebview-mcp 的 `_ready_from`。
5. 打包：按第四节 spec 构建 onedir，确认 `_internal/playwright/driver/` 在产物内。
6. 安装包：Inno Setup 收整目录，用户自定义位置。
7. 端到端验收：安装后启动，确认内置驱动读到自身 DOM、改属性读回、截图成功。

## 六、能力边界与风险

- 页面层（DOM/点击/填表/evaluate/截图/抓包）全可用；窗口状态 `Browser.getWindowBounds/setWindowBounds` 可读写（实测可最小化/恢复）；托盘图标、系统原生菜单、原生文件/消息对话框 CDP 够不到，需 pywebview `create_file_dialog` 等原生 API 或宿主桥。
- 开 CDP 端口等于本机开调试入口；自指场景绑 localhost、用方案 A、端口只本机可达，不在公网/多用户环境暴露。
- `webview.settings` 只在 start 前有效；端点/页面 id 运行时现读不写死。
- Playwright driver 与 Python 包须同版本（`collect_data_files('playwright')` 保证）。
