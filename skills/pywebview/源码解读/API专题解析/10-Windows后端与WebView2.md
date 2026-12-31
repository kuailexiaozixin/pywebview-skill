# 10 · Windows 后端与 WebView2

> 核心：`guilib.py`（平台分发）、`winforms.py`（WinForms 宿主与模块级 API）、`edgechromium.py`（WebView2 WinForms 控件）、**`webview2core.py`（WebView2 核心共享层）**、`win32.py`（DPI/DWM/原生对话框/拖拽）。
> 何时查阅官方 WebView2 Runtime 文档、每篇对应本技能哪段源码，见 [03-WebView2与AndroidWebView官方文档运用指南](../03-WebView2与AndroidWebView官方文档运用指南.md)。

## 1. 平台分发（guilib.py:118-136）

Windows 平台下 `initialize(gui)` 的加载顺序：

```python
elif platform.system() == 'Windows':
    if forced_gui == 'qt':
        guis = ['qt', 'winforms', 'winui3']
    elif forced_gui == 'winui3':
        guis = ['winui3']          # 显式指定，不 fallback
    elif forced_gui == 'edgechromium':
        guis = ['winforms']        # 显式指定 WinForms 渲染器
    else:
        guis = ['winforms', 'winui3']   # 默认顺序

    if not _try_import(guis):
        raise WebViewException(...)
```

- 默认先尝试 `winforms`（pythonnet + Edge WebView2），失败后尝试 `winui3`（Windows App SDK / WinRT，需显式 `gui='winui3'` 时方允许）。
- 成功后 `guilib.setup_app()` 初始化，`guilib.renderer` 取值为 `'winforms'` 或 `'winui3'`，被 `__init__.py:start()` 捕获为 `renderer` 变量，传入 `load_js_files(window, renderer)` 和各后端。

## 2. WinForms 宿主（winforms.py:167-256，856-917）

### 2.1 BrowserView.BrowserForm（winforms.py:167-256）

`BrowserView` 下嵌套的 `BrowserForm(WinForms.Form)` 是单窗口宿主：

- **窗口大小与缩放**（winforms.py:178-193）：`StartPosition = Manual`（避免自动居中导致尺寸错误）；先访问 `Handle` 拿 DPI 缩放（`GetDpiForWindow`），再按 DPI 换算 `Size` 与 `MinimumSize`；可选指定 `initial_x / initial_y`，或按 `screen` 居中，或 `CenterToScreen()`。
- **边框与全屏**（winforms.py:215-250）：`resizable=False` 时 `FixedSingle` 禁用最大化按钮；`maximized` → `WindowState.Maximized`，`minimized` → `WindowState.Minimized`；`fullscreen` 时 `toggle_fullscreen()`；`shadow` 且非透明时 `enable_window_shadow(hwnd)`（DWM 阴影），`frameless` 时 `apply_frameless_style()`（`remove_caption` 去掉标题栏，留框架/圆角/阴影取决于 `transparent`）。
- **图标与焦点**（winforms.py:226-280）：优先 `_state['icon']`，否则 `ExtractIconW` 提取进程图标；`focus=False` 时 `WS_EX_NOACTIVATE` 避免窗口抢焦点。
- **注册事件与透明度**（winforms.py:282-293）：`HandleCreated`、`Activated`、`Shown`、`FormClosed`、`FormClosing`、`Resize`、`Move`；透明窗口设 `BackColor = Color.Black`（DWM 将黑像素视为透明），否则 `ColorTranslator.FromHtml(background_color)`。
- **浏览器挂载**（winforms.py:265-266）：`self.browser = Chromium.EdgeChrome(self, window, cache_dir)`，`self.webview = self.browser.webview`，控件 `Dock = Fill`，`BringToFront()`。

### 2.2 create_window()（winforms.py:856-917）

```python
def create_window(window):
    def create():
        browser = BrowserView.BrowserForm(window, cache_dir)
        BrowserView.instances[window.uid] = browser
        window.events.before_show.set()
        if window.hidden:
            browser.Show(); browser.Hide(); browser.Opacity = 1
        elif window.transparent:
            browser.Show(); browser.Hide()   # 透明窗口需在 Navigating 前先显示再隐藏
        else:
            browser.Show()
        _main_window_created.set()
        if window.uid == 'master':
            timer = WinForms.Timer()   # 500ms 轮询，让 Python 主线程能处理 SIGINT
            timer.Start()
            app.Run()
    app = WinForms.Application
    if window.uid == 'master':
        signal.signal(signal.SIGINT, _sigint_handler)
        init_storage()
        if sys.getwindowsversion().major >= 6:
            windll.user32.SetProcessDPIAware()
        thread = Thread(ThreadStart(create))
        thread.SetApartmentState(ApartmentState.STA)
        thread.Start()
        while thread.IsAlive:
            thread.Join(500)
    else:
        _main_window_created.wait()
        i = list(BrowserView.instances.values())[0]
        i.Invoke(Func[Type](create))
```

- 主窗口在新的 **STA 线程**上运行，随后 `WinForms.Application.Run()` 阻塞该线程。
- 子窗口调用 `i.Invoke(...)` 挂到主窗口的 UI 线程创建。
- 子窗口创建前等待 `_main_window_created`（主窗口先就绪）。
- `init_storage()`：`private_mode=False` 或设置了 `storage_path` 时，缓存目录为 `%APPDATA%/pywebview`；否则用 `tempfile.TemporaryDirectory().name`（临时目录，进程退出自然清理，WebView2 私有模式下不会持久化 cookies）。

### 2.3 模块级 API（winforms.py:923-1201）

`window.py` 的方法调用 `self.gui.xxx(...)`，实际上就是 winforms 的模块级函数，它们在 UI 线程 `Invoke` 下操作 `BrowserView.instances[uid]`：

- `set_title(title, uid)`：设置窗口标题（`_state['menu']` 相关与标题同步）。
- `show` / `hide` / `toggle_fullscreen`：窗口显示/隐藏/全屏切换。
- `resize(width, height, uid, fix_point)` / `move(x, y, uid)`：几何调整。
- `maximize(uid)` / `minimize(uid)` / `restore(uid)`：窗口状态。
- `destroy_window(uid)`：关闭窗口，清理 `_stop_server`（若有独立服务器则停掉）。
- `evaluate_js(script, uid, parse_json)`：委托 `BrowserView.instances[uid].browser.evaluate_js(script, parse_json)`。
- `get_position(uid)` / `get_size(uid)` / `get_screens()`：窗口位置、尺寸、显示器列表。
- `load_url(url, uid)` / `load_html(content, base_uri, uid)`：页面导航。
- `clear_cookies(uid)` / `clear_data(data)`：浏览器数据清除（见下）。
- `get_cookies(uid)` / `get_current_url(uid)`：Cookie 读取与当前 URL。
- `add_tls_cert(certfile)`：本地 SSL 证书下发到 WebView2（见 `__init__.py:start()` SSL 步骤）。

## 3. WebView2 控件（edgechromium.py:1-442）

### 3.1 WinFormsEdgeChrome 继承 WebView2Core（edgechromium.py:66-102）

```python
self.webview = WebView2()
props = CoreWebView2CreationProperties()
if runtime_path: props.BrowserExecutableFolder = runtime_path   # 自定义 WebView2 运行时
props.UserDataFolder = cache_dir
props.set_IsInPrivateModeEnabled(_state['private_mode'])
props.AdditionalBrowserArguments = self._build_browser_args()
self.webview.CreationProperties = props
self.form = form
self.webview.Dock = WinForms.DockStyle.Fill
self.webview.BringToFront()
self.syncContextTaskScheduler = TaskScheduler.FromCurrentSynchronizationContext()
self.webview.DefaultBackgroundColor = Color.FromArgb(255, r, g, b)
if window.transparent:
    self.webview.DefaultBackgroundColor = Color.Transparent
self.webview.EnsureCoreWebView2Async(None)
```

- **依赖加载**（edgechromium.py:19-42）：`clr.AddReference('System.Windows.Forms')` 等，加载 `Microsoft.Web.WebView2.Core.dll` / `Microsoft.Web.WebView2.WinForms.dll`（`interop_dll_path` 逻辑：本地 `webview/lib`、exe 同目录、PyInstaller `_MEIPASS`；netfx 需要 `net462/` 子目录）。
- **事件订阅**（edgechromium.py:100-103）：`CoreWebView2InitializationCompleted` → `on_webview_ready`；`NavigationStarting` → `on_navigation_start`；`NavigationCompleted` → `on_navigation_completed`；`WebMessageReceived` → `on_script_notify`。

### 3.2 WebView2Core（webview2core.py:52-285）

WebView2 核心共享层（与 WinUI3 共用），负责：

- **evaluate_js**（edgechromium.py:114-154）：UI 线程 `Invoke` 下 `ExecuteScriptAsync`，`parse_json=True` 时通过 `Semaphore` 同步等待结果；`parse_json=False`（`run_js` 通道）直接 fire-and-forget。
- **clear_data / get_cookies**：通过 `CoreWebView2.Profile.ClearBrowsingDataAsync` / `CookieManager.GetCookiesAsync`，带线程锁与信号量。
- **load_html / load_url**：`CoreWebView2.NavigateToString` / `CoreWebView2.Navigate`（未初始化先 `EnsureCoreWebView2Async`）。
- **_route_script_message**（webview2core.py:120-168）：解析 `WebMessageReceived` 的 JSON，分发到 `'FilesDropped'`（拖拽文件，用 `get_additional_objects` 惰性获取）、`_pywebviewAlert`（模态 alert）、`pywebviewStartDrag`（frameless 窗口拖拽）、`console`，其余走 `js_bridge_call`。
- **_compute_request_header_diff**（webview2core.py:170-195）：`request_sent` 事件后对比原始请求头与修改后的 header，返回 `extra` / `missing` 或 `CANCEL_REQUEST`（handler 返回 False → 返回空 204 响应取消导航）。
- **_fire_response_event**（webview2core.py:197-207）：`response_received` 事件，重复 header（如 Set-Cookie）用逗号连接。
- **_should_allow_download**（webview2core.py:209-213）：`ALLOW_DOWNLOADS` 为 False 时拒绝并记录日志。
- **_clear_user_data**（webview2core.py:228-252）：`private_mode=True` 且未设 `storage_path` 时，等待进程退出（最多 5 s）后递归删除 `user_data_folder`。

### 3.3 导航与注入（edgechromium.py:303-438）

- `on_webview_ready`（303-338）：初始化成功后挂载 `SourceChanged`、`NewWindowRequested`、`AddWebResourceRequestedFilter('*')`、`WebResourceResponseReceived`、`WebResourceRequested`、可选 `ServerCertificateErrorDetected`、`DownloadStarting`，应用 Settings（DevTools、脚本、上下文菜单等），私有模式下清空 Cookie（首个窗口）、执行初始加载（URL 或 HTML），debug 模式下打开 DevTools。
- `on_navigation_start`（361-364）：`window._invalidate_js_api()` 清除桥接凭证（导航后必须重新注入）。
- `on_navigation_completed`（416-423）：记录当前 URL（HTML 内容为 None），`inject_pywebview(renderer, self.pywebview_window, url)` 注入 JS 桥接。
- `raise_if_in_navigation_completed`（433-438）：在 `before_load` handler 内直接调用 `evaluate_js` 会死锁（WebView2 不在嵌套消息循环中投递异步结果），故显式抛 RuntimeError，引导移至后台线程。

### 3.4 _build_browser_args（webview2core.py:72-79）

```python
args = '--disable-features=ElasticOverscroll'
if settings['ALLOW_FILE_URLS']:
    args += ' --allow-file-access-from-files'
if settings['REMOTE_DEBUGGING_PORT'] is not None:
    args += f' --remote-debugging-port={settings["REMOTE_DEBUGGING_PORT"]}'
return args
```

### 3.5 WebView2 浏览器扩展（环境开关与 Profile 接口）

`Microsoft.Web.WebView2.Core.dll` 提供原生浏览器扩展能力，pywebview 本身未封装为 Python 接口，但底层接入点可在后端扩展：

- **开关**：`CoreWebView2EnvironmentOptions.AreBrowserExtensionsEnabled`（Win32 对应 `ICoreWebView2EnvironmentOptions6::get_/put_AreBrowserExtensionsEnabled`），默认 `False`。**环境级选项，必须在环境创建前打开**，环境创建后无法更改，否则 `AddBrowserExtensionAsync` 不生效。
- **管理入口**：`CoreWebView2.Profile` 上的 `AddBrowserExtensionAsync(String extensionFolderPath)` 接收已解包的扩展目录并返回 `CoreWebView2BrowserExtension`；`GetBrowserExtensionsAsync()` 列出已加载扩展；扩展对象提供 `Id`/`Name`/`IsEnabled`、`RemoveAsync()`、`EnableAsync(Boolean)`（`True` 启用、`False` 停用；无独立的 `DisableAsync`）。
- **调用链**：创建环境前打开开关 → 创建环境与控制器 → 取 `Profile` → 加载扩展目录 → 按需启停或移除。

两个 Windows 后端的接入条件不同（选自真实源码）：

- [`edgechromium.py`](../../pywebview/webview/platforms/edgechromium.py) 的 `WinFormsEdgeChrome.__init__` 使用 `CoreWebView2CreationProperties()`，只设置可执行目录、用户数据目录、隐私模式与附加浏览器参数，**不构造 `CoreWebView2EnvironmentOptions`，没有扩展开关入口**。
- [`winui3.py`](../../pywebview/webview/platforms/winui3.py) 构造 `env_options = CoreWebView2EnvironmentOptions()`（winui3.py:368），再传给 `CoreWebView2Environment.create_with_options_async`（winui3.py:383）——即在环境创建前打开扩展开关的位置。

经 pythonnet 写 .NET 属性时须使用与程序集一致的 CamelCase 名称，如 `env_options.AreBrowserExtensionsEnabled = True` 或 `set_AreBrowserExtensionsEnabled(True)`；写成 snake_case 的 `are_browser_extensions_enabled` 只会落到 Python 侧属性，**不会修改 .NET 对象**，开关仍为默认值。各条安装/加载/开发路线的实测约束、CRX3 解包与生命周期治理见 [扩展API签名与后端开关](../扩展专题解析/01-WebView2扩展API与后端接入点.md)。

## 4. 关键依赖关系图（Windows）

```text
start()
  ├─ initialize(gui='winforms'|'winui3')        guilib.py
  │   └─ guilib.setup_app()                      EnableVisualStyles / SetCompatibleTextRenderingDefault
  ├─ load_js_files(window, renderer)             util.py:1004  (api.js / state.js / customize.js / finish.js)
  ├─ window._initialize(guilib)                  window.py:232  → events.initialized.set(renderer)
  └─ guilib.create_window(window)                winforms.py:856
      ├─ BrowserView.BrowserForm(window, cache_dir)   ← WinForms 宿主 + WebView2 控件
      ├─ ensure_core_web_view2_async            edgechromium.py:112  (异步)
      └─ on_webview_ready
           ├─ on_navigation_start  → _invalidate_js_api
           └─ on_navigation_completed → inject_pywebview(renderer, window, url)
                ├─ before_load  → JS 注入（window.pywebview 对象）
                └─ loaded
```

## 5. webview/lib 资产清单与加载机制

`webview/lib/` 是仓库随包的**二进制运行时资产目录**（非 Python 源码），共 9 项资产，按消费方分三组：

| 资产 | 消费方 | 加载机制 |
|---|---|---|
| `Microsoft.Web.WebView2.Core.dll` + `.WinForms.dll`（扁平布局，.NET Core 目标） | edgechromium / winforms（coreclr 运行时） | `interop_dll_path` 命中 `lib/` 根 |
| `net462/Microsoft.Web.WebView2.{Core,WinForms}.dll`（.NET Framework 4.6.2 目标） | 同上的 netfx 运行时降级路径 | `interop_dll_path` 仅在 `PYTHONNET_RUNTIME=netfx` 时命中 `net462/` 子目录 |
| `runtimes/win-{x64,arm64,x86}/native/WebView2Loader.dll` | WebView2 原生加载器 | `edgechromium.py:41-42` 把三个平台目录全部追加进进程 `Path` |
| `pywebview-runtimeconfig.json` | pythonnet coreclr | `configure_coreclr()` 设 `PYTHONNET_CORECLR_RUNTIME_CONFIG` |
| `pywebview-android.jar` | Android 后端 | `android_jar_path()`（util.py:1184-1185）直接拼 `lib/` 路径 |
| `Microsoft.Web.WebView2.LICENSE.md` | 合规 | WebView2 二进制属 Microsoft 代码，重分发须随包附 LICENSE（BSD 3 条款） |

### 5.1 interop_dll_path 全函数拆解（util.py:1134-1164）

```text
candidate_paths(base_dir):
  ├─ netfx 且 dll 名 ∈ {Core, WinForms} → [base_dir/net462/<dll>]          # 单候选
  └─ 其余                                → [base_dir/<dll>, base_dir/runtimes/<dll>/native]
base_dirs（按序）:
  1. webview/lib                      # 未冻结：源码目录内
  2. dirname(sys.argv[0])             # 冻结：dll 与 exe 同目录
  3. sys._MEIPASS                     # PyInstaller onefile 解包目录
  4. dirname(sys.executable)          # cx_Freeze 冻结目录
对每个 base_dir × candidate 做 os.path.exists 探测，首命中即返回；全 miss 抛 FileNotFoundError
```

要点：

- **netfx 双布局的由来**：扁平布局的 `WinForms.dll` 目标框架是 .NET Core，netfx（.NET Framework）CLR 无法加载；`net462/` 子目录存同名的 .NET Framework 4.6.2 目标程序集。选择器只看环境变量 `PYTHONNET_RUNTIME`，不看实际 CLR 版本，所以选错运行时（如 coreclr 不可用却被强制 netfx）时，命中 `net462` 路径但加载仍可能失败。
- **`runtimes/<dll>/native` 候选**是 NuGet 风格的按 RID 布局：`WebView2Loader.dll` 只有三套（`win-x64`/`win-arm64`/`win-x86`），没有平台专属的 `WebView2Loader` 目录名，靠 `edgechromium.py:41-42` 把 `interop_dll_path('win-arm64')` 等**目录本身**（非 dll）追加进 `Path`，让原生加载器按当前进程位数自取对应 `WebView2Loader.dll`。
- 冻结路径优先级：`_MEIPASS`（PyInstaller）先于 cx_Freeze 目录，二者互斥（`elif`），只补其一。

### 5.2 pywebview-runtimeconfig.json 与 coreclr 启动链（util.py:195-264）

`configure_coreclr()`（util.py:195-207）做两件事，均用 `os.environ.setdefault`（**尊重使用方已有配置**）：

1. `PYTHONNET_CORECLR_RUNTIME_CONFIG` → `webview/lib/pywebview-runtimeconfig.json`。该 JSON 声明 `tfm=net6.0-windows`、`framework=Microsoft.WindowsDesktop.App 6.0.0`、`rollForward=LatestMajor`——`rollForward` 让机器上已装的更新版 .NET Desktop 运行时（如 8.x）可被借用，无需随包分发 runtime。
2. x64 Python 跑在 **Windows ARM64** 时（`sysconfig.get_platform() == 'win-amd64'`），`DOTNET_ROOT`/`DOTNET_ROOT_X64` 指向 `%ProgramFiles%\dotnet\x64`（ARM64 系统的 x64 旁置安装）；原生 arm64 Python（`win-arm64`）不动这两个变量。

`select_runtime()`（util.py:220-264）的决策顺序：

```text
pythonnet 已 import？
├─ 是 → 读 get_runtime_info().kind：'CoreCLR'→coreclr / '.NET Framework'→netfx / 'Mono'→mono
│       已是 coreclr 以外的运行时直接沿用，不重选；kind 未知抛 RuntimeError
└─ 否 → 环境变量 PYTHONNET_RUNTIME：
        'default' → win32 取 netfx / 其它取 mono；显式值（coreclr/netfx/mono）必须遵守
        未设置 → 先 configure_coreclr() 再试 load('coreclr')
        └─ 失败 → 降级 load('netfx')；两者都失败抛 RuntimeError（带双错误原因）
```

`_load`（util.py:210-217）每次加载前**先 `sys.modules.pop('clr','pythonnet')` 清缓存**——pythonnet 每进程只能绑一个 CLR，重选运行时必须清模块。

`_pythonnet.py`（15 行，import 即副作用）是这条链的**单一属主**：`winforms.py:15` 与 `edgechromium.py:10` 都 `from webview._pythonnet import clr`，由它先 `select_runtime()` 再 `import clr`。文件 docstring 点明设计动机——各后端不再各自声明「运行时须先于 pythonnet 选定」这条易碎规则；若有人绕过 `_pythonnet` 直接 import 后端，`select_runtime` 不执行，pythonnet 落到 **netfx 默认**，在 Windows ARM64 上即不可用。

### 5.3 加载序列与冻结收集

edgechromium 模块 import 时的完整序列（[edgechromium.py:19-42](../../pywebview/webview/platforms/edgechromium.py)）：

```text
clr.AddReference('System.Windows.Forms' / 'System.Collections' / 'System.Threading')
clr.AddReference(interop_dll_path('Microsoft.Web.WebView2.Core.dll'))      # L30
clr.AddReference(interop_dll_path('Microsoft.Web.WebView2.WinForms.dll'))  # L31
from Microsoft.Web.WebView2.Core import ...                                  # L33-37
for platform in ('win-arm64', 'win-x64', 'win-x86'):                       # L41
    os.environ['Path'] += ';' + interop_dll_path(platform)
```

注意 L41 传的是**平台目录名**而非 dll 名：`interop_dll_path('win-arm64')` 在 netfx 环境下（不在双 dll 名单）回落到 `lib/runtimes/win-arm64/native` 候选，因此该循环实际解析出 `runtimes/win-*/native` 目录；在 netfx 下若 `lib/` 根没有 `win-arm64` 目录会抛 `FileNotFoundError`——但 netfx 路径上 WebView2 仍可用（原生加载器由 .NET 运行时自行解析），该循环是**尽力而为**的 PATH 补丁。

PyInstaller 冻结侧由 [`__pyinstaller/hook-webview.py`](../../pywebview/webview/__pyinstaller/hook-webview.py)（10 行）完成收集：

```python
if is_win:
    datas = collect_data_files('webview', subdir='lib')      # lib/ 全部文件 → onefile 内
    binaries = collect_dynamic_libs('webview')                # runtimes/*/native → 动态库
datas += collect_data_files('webview', subdir='js')          # js/ 全平台都要
```

`collect_data_files(subdir='lib')` 递归收集 `lib/` 下**所有**文件（含 LICENSE 与 android.jar），冻结后 `interop_dll_path` 的 `_MEIPASS` 候选（§5.1 base_dir 3）即可命中——这就是「源码态 `webview/lib` 与冻结态 `_MEIPASS` 内容等价」的契约。

### 5.4 Android jar 与合规边界

- `android_jar_path()`（util.py:1184-1185）只有一行：`lib/pywebview-android.jar` 相对 `util.py` 所在目录拼路径，无多候选、无环境变量——jar 是 Kivy/Buildozer 构建 APK 时由 Java 侧源码（`build.gradle:32` 的 `task jar`）预编译进来的，运行时只读。Android 后端另有 Windows 桌面没有的 Cookie 管理：`platforms/android/__init__.py:135-150` 经 jnius 调 `CookieManager.getInstance()` 的 `setAcceptCookie`/`flush` 与 `WebView.getCookie`/`setCookies`。
- **合规**：`lib/Microsoft.Web.WebView2.LICENSE.md` 是 Microsoft BSD 3 条款许可的随包声明，随 `collect_data_files` 一起进冻结产物。自行再分发 onefile 时该文件不得剥离；`lib/net462/` 与扁平 dll 同源，许可同样适用。

## 6. 常见排错锚点

| 现象 | 源码位置 |
|---|---|
| `WebView2 runtime not found` | edgechromium.py:30-31（`clr.AddReference(interop_dll_path(...))`），`platforms/webview2core.py`、`win32.py` 检查 `ProgramFiles/dotnet/x64` |
| `evaluate_js()` 死锁 | edgechromium.py:433-438（`raise_if_in_navigation_completed`），说明在 `before_load` handler 内调用 |
| 页面导航后 JS API 失效 | edgechromium.py:362（`on_navigation_start` → `_invalidate_js_api`），需重新注入 |
| 透明窗口背景黑 | winforms.py:268-270（`BackColor = Color.Black`，DWM 透明处理） |
| 下载被阻止 | webview2core.py:209-213（`ALLOW_DOWNLOADS`） |
| 证书错误 | webview2core.py:84-103（`_allow_certificate`：`IGNORE_SSL_ERRORS` 或本地自签证书） |
| 二次实例窗口未显示 | winforms.py:917-920（子窗口等待 `_main_window_created` 再 `Invoke`） |