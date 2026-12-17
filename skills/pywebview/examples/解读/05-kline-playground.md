# KLinePlayground 深度解读

> 这是**前后端分离 + WebView2 运行时随包分发**的范本。与其它示例"js_api 直接驱动"不同，它把 pywebview 当作纯窗口壳：后端是独立 Flask 服务、前端是数据可视化页面，窗口只指向本地 URL。它解决两个部署难题：如何让窗口等后端就绪再开、如何在离线机器上安装 WebView2 运行时。
> 项目本体：[../KLinePlayground/](../KLinePlayground/)　|　项目 README：[../KLinePlayground/README.md](../KLinePlayground/README.md)
> 上游：[`fat7/KLinePlayground`](https://github.com/fat7/KLinePlayground) @ `6b2166d`（上游完整快照）

## 一、它解决什么问题

KLinePlayground 是 A 股 K 线复盘训练工具，核心逻辑（数据、算法、图表）全在 Flask 后端 + 前端 JS（lightweight-charts）。pywebview 只承担"给 Web 应用套一个桌面窗口"。它要证明：① 前后端彻底分离时，pywebview 如何用最简 `create_window(url=...)` 接入；② 后端在线程里启动、窗口必须等它就绪；③ 目标机器没装 WebView2 时如何离线安装。

## 二、架构分层

```
main_pywebview.py（窗口壳入口）
├── KLineTrainerApp
│   ├── find_free_port()       bind ('127.0.0.1', 0) 探测空闲端口
│   ├── start_flask_server()   daemon 线程跑 flask_app.run
│   ├── get_frontend_url()     http://127.0.0.1:{port}/
│   └── check_dependencies()   逐包 __import__ 检查
├── get_resource_path()        开发态/冻结态资源路径（sys._MEIPASS）
└── main()：检查依赖 → 起 Flask 线程 → 健康轮询 → create_window(url) → start
backend/app_enhanced.py         Flask 后端（K 线数据 / API / /api/health）
frontend/                      数据可视化前端
installer_source/
├── MicrosoftEdgeWebview2Setup.exe   离线 WebView2 Evergreen bootstrapper
├── setup.py                    注册表查版本 → 决定是否安装 → 装应用
└── Installer.spec              打包
```

## 三、核心机制链一：从起服务到开窗的时序

1. **依赖预检**（`check_dependencies`）：遍历 `['flask','flask-cors','pandas','numpy','pywebview']`，用 `__import__(package.replace('-','_'))` 动态检查（flask-cors → flask_cors），缺则打印 pip 命令并 `sys.exit(1)`。**在此处就把失败挡在开窗之前**。
2. **探测空闲端口**（`find_free_port`）：`s.bind(('127.0.0.1', 0))` 让 OS 分配临时端口，`s.getsockname()[1]` 取回后立即关闭。端口 0 探测比固定端口更不易冲突。
3. **后台起 Flask**（`start_flask_server`）：daemon 线程里 `flask_app.run(host='127.0.0.1', port=self.port, debug=False, use_reloader=False)`。`use_reloader=False` 关键——Flask 的 reloader 会 fork 出子进程，线程里跑会出问题，且打包态不需要热重载。同时按 `sys.frozen` 决定 data/users 目录位置（冻结态在 EXE 同级，开发态在项目根）。
4. **健康门控**（`main` 的轮询）：`health_url = http://127.0.0.1:{port}/api/health`，最多 30 次、每次 `urlopen(timeout=1)` + `sleep(0.5)`（约 15 秒上限），200 即 ready。**这是"服务就绪等待"的标准模式——没有它，窗口会在 Flask 还没监听时就加载 URL，得到连接拒绝的空白页**。对应 [05 服务与窗口集成](../../references/05-server-window-integration.md) 的就绪等待纪律。
5. **开窗**：`create_window(title, url=f"http://127.0.0.1:{port}/", width=1400, height=900)`——**无 js_api**，纯壳；窗口内容完全由 Flask + 前端决定。`webview.start(debug=False)` 最简启动。

**链条结论**：`依赖预检 → 空闲端口 → daemon 起服务 → 健康门控轮询 → create_window(url)`。这条链是"自有框架服务 + 原生窗口"形态的最小正确实现，比直接 `create_window(html)` 多了服务生命周期管理。

## 四、核心机制链二：WebView2 运行时离线分发

`installer_source/setup.py` 解决"目标机器没 WebView2 怎么办"：

1. **注册表查版本**（`get_webview2_version`）：查 `SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-...}`（WebView2 Runtime 的 CLSID），兼容 32/64 位（`WOW6432Node`），读 `pv` 值，排除 `"0.0.0.0"`。
2. **决定安装**：`main_install` 先查版本，有则打印跳过；无则 `install_webview2()`。
3. **离线 bootstrapper**： installer 找同目录的 `MicrosoftEdgeWebview2Setup.exe`（随仓库带的 Evergreen 安装器），`get_resource_path` 兼容冻结态。**这是本例独特点**——仓库自带离线安装器，不依赖在线下载。
4. **装后复验**：装完再查一次版本，确认成功。

**与 StellarHub 的对照**（README 原文已点明）：StellarHub 的 Inno 安装器缺 WebView2 时从 Microsoft 在线下 bootstrapper（`StellarHub.iss` 的 `NeedsWebView2` 检查），KLine 则是离线 exe 随包——前者包小但需联网，后者包大但离线可用。取舍取决于部署环境。

## 五、设计思想与原则

1. **壳与业务彻底分离**：pywebview 不碰业务逻辑，只做窗口；后端可独立开发测试，前端可不改 pywebview 换浏览器。
2. **就绪门控前置**：开窗前确保依赖齐、服务活，把"白屏/连接拒绝"挡在源头。
3. **端口动态分配**：bind 0 探测而非硬编码，多实例/端口占用场景更稳。
4. **部署环境自适应**：`sys.frozen`/`sys._MEIPASS` 判断决定资源与数据路径，一份代码跑开发态和打包态。
5. **运行时依赖显式管理**：把 WebView2 当作需要检测和安装的外部依赖，而非假设已存在。

## 六、pywebview API 精解

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(title, url=http_url, width=, height=)` | 纯壳，无 js_api | url 指向本地 Flask 服务 |
| `webview.start(debug=False)` | 最简启动 | 无 gui 参数，走默认后端链 |
| （无）js_api | 不用桥 | 前后端通信走 HTTP，不经 pywebview 桥 |

> 注意：这一例故意**不用** js_api/state/evaluate_js 等 pywebview 核心机制——它的价值恰恰在于展示"pywebview 可以只是一个 Web 窗口壳"。需要桥接的例子见 [01](01-react-boilerplate.md)~[04](04-stellarhub.md)。

## 七、可借鉴实践

- 自有后端服务 + 原生窗口：务必加"健康门控轮询"，别假设服务立即就绪。
- 探测空闲端口用 `bind(('127.0.0.1',0))`，不要用固定端口。
- Flask 在线程里跑必须 `use_reloader=False`。
- 冻结态资源路径统一走一个 `get_resource_path()`（本例 `sys._MEIPASS`）——与 [07 PyInstaller 集成](../../references/07-pyinstaller-intergration.md) 的路径适配一致。
- 外部运行时依赖（WebView2/VC++）显式检测+安装，别假设目标机已装。

## 源码级机制链：服务就绪门 + 端口探测

沿 `main_pywebview.py` 的真实行号串起"起 Flask → 等 healthz → 才 create_window"：

1. **端口探测**（`main_pywebview.py:32-36`）：`find_free_port()` 用 socket 试绑拿空闲端口，避免固定端口冲突；结果存 `self.port`（第 30 行），后端与窗口 URL 共用。

2. **后台起服务**（`main_pywebview.py:38, 116-118`）：`start_flask_server()` 作为 `threading.Thread(target=..., daemon=True)` 的 target 在后台线程跑（第 116-118 行），不阻塞主线程。

3. **就绪轮询门**（`main_pywebview.py:123-140`）：`health_url = f"http://127.0.0.1:{port}/api/health"`（第 126 行），最多 30 次 `urllib.request.urlopen(health_url, timeout=1)`（第 130 行）+ `time.sleep(0.5)`，拿到 200 才置 `is_ready = True`；超时则 `sys.exit(1)`。**这就是首帧白屏的对冲**：窗口在服务未就绪时不建，避免加载失败页。

4. **建窗**（`main_pywebview.py:149`）：`webview.create_window(title=..., url=f"http://127.0.0.1:{port}/", ...)` 用同一端口；第 169 行 `webview.start(debug=False)`。

**链条结论**：`find_free_port → 后台线程起服务 → healthz 轮询（30×0.5s）→ create_window(url) → start`。这是"自有框架服务 + 原生窗口"形态的标准就绪门，与 [05 服务与窗口集成](../../references/05-server-window-integration.md) 呼应。


## 八、局限与批判

- `create_window` 无 `js_api`，前后端通信全靠 HTTP——若要做"原生文件对话框""窗口控制"等桌面特有功能，仍需引入 js_api，本例未覆盖。
- `check_dependencies` 用 `__import__` 检查，对包名与导入名不一致的库会误报（如 `pillow`→`PIL` 已由 `replace('-','_')` 部分处理，但不通用）。
- `find_free_port` 探测与实际绑定之间存在 TOCTOU 竞态（端口可能被别的进程抢占）——生产可用重试或让 Flask 自己报实际端口。
- 随包带 `MicrosoftEdgeWebview2Setup.exe` 增大安装包体积且需随上游更新，长期维护成本高于在线下载方案。

## 九、关键文件索引

| 文件 | 职责 |
|---|---|
| `webview_app/main_pywebview.py` | 窗口壳入口：端口探测/Flask 线程/健康门控/create_window |
| `backend/app_enhanced.py` | Flask 后端（K 线数据、API、`/api/health`） |
| `frontend/js/lightweight-charts.*.js` | 前端图表库 |
| `installer_source/setup.py` | WebView2 注册表检测 + 离线安装 + 应用安装 |
| `installer_source/Installer.spec` / `KLineTrainerOneFile.spec` | 打包配置 |
