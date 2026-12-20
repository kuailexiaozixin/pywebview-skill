# PyInstaller 打包集成（pywebview 专属）

> 本文只讲 **pywebview 应用打包成 EXE 时专属**的注意事项——后端 hidden-import、WebView2 运行时、pythonnet、冻结构态的资源/数据路径、onefile sidecar、窗口视觉质检。
> 通用的 PyInstaller 打包知识（onefile/onedir 取舍、命令参数、spec、hook、version_info、路径适配、冒烟脚本、Inno Setup 安装包制作、跨平台矩阵）按 [PyInstaller 官方文档](https://pyinstaller.org/en/stable/)（[模式选择](https://pyinstaller.org/en/stable/usage.html#onefile-and-onedir)、[spec](https://pyinstaller.org/en/stable/spec-files.html)、[hook](https://pyinstaller.org/en/stable/hooks.html)、[运行时路径](https://pyinstaller.org/en/stable/runtime-information.html)）与 [Inno Setup 官方文档](https://jrsoftware.org/ishelp/) 取舍，本文只展开 pywebview 专属层。

## 打包模式：onedir 为准

工程上推荐 `--onedir`：onefile 每次启动都要解压到临时目录（`_MEIxxxxxx`）、启动慢、难排查；onedir 不解包、启动快、依赖可见。代价是产出散文件夹——故再用 **Inno Setup** 做成安装包、安装位置由用户自定义（安装包要点见下文与 PyInstaller 官方 Inno Setup 集成说明）。onefile 仅作用户明确要单文件时的备选。

误报归因：标准 PyInstaller 的 onefile/onedir 误报率无显著差异，真正诱因是 UPX 压缩、未签名、默认 bootloader 签名。故加 `--noupx`，分发前用 `signtool` 签名（含时间戳）；不要把"onedir 误报少"当因果。

## 打包入口与时序

用冻结感知入口（pyinstaller 技能的通用模板 `templates/generic-desktop/src/main.py.tmpl`，MODE 三态 + `sys.frozen` 分叉；本技能 `templates/project-blueprints/src/main.py.tmpl` 是源码运行版、无冻结分叉）：资源目录指向 `sys._MEIPASS`（只读），可写数据默认放 `sys.executable` 同级（EXE 旁）——安装位置由用户自定义、默认可写，程序数据一体、可整体搬移；仅当用户把程序装进只读目录时才改用 `%APPDATA%`。时序：先启动 Web 服务、绑定 `127.0.0.1`、等 HTTP 就绪再开窗；uvicorn `reload=False`；打包默认 `debug=False`（除非明确要 DevTools）。真实项目的 spec 与入口见 `examples/` 下 StellarHub/KLine 等。

## pywebview hooks 与平台后端 hidden-import

pywebview 自带 PyInstaller hook，只收集 `webview/lib`、`webview/js` 等运行时文件，**不负责平台后端的 hidden-import**，仍需按目标平台显式声明后端模块：

```text
--hidden-import clr
--hidden-import webview.platforms.winforms
--hidden-import webview.platforms.edgechromium
```

macOS / Linux 后端分别为 `webview.platforms.cocoa`（+pyobjc）、`webview.platforms.gtk`（+gi）。项目特有的懒加载模块写进项目 `src/pyinstaller_hidden_imports.txt`，不把专有模块硬编码进通用构建驱动。

### 各平台后端矩阵（pywebview 专属）

| 平台 | 默认后端 | hidden-import | 原生运行时 |
|---|---|---|---|
| Windows | WinForms + WebView2 | `winforms`/`edgechromium`/`clr` | WebView2 Runtime（系统） |
| macOS | Cocoa | `cocoa` + pyobjc | pyobjc（pip） |
| Linux | GTK | `gtk` + gi | PyGObject（apt+pip） |

CEF 后端（`cefpython3`）仅支持到 Python 3.9，现代 Python（≥3.10）下不能当跨平台一致后端；Qt 后端须装 QtWebEngine（QtWebKit 不支持 DevTools 调试）。各 OS 不能交叉编译，须在目标 OS 各自构建。

## Windows WebView2 运行时

Windows 上 pywebview 默认走 Edge WebView2。目标机若无 WebView2 Runtime，交付说明要给出微软 Evergreen Runtime 安装方式。**不要在用户不知情时静默安装软件**；是否随包捆绑、来源与许可都写进交付文档，无离线需求时优先引导用户装官方件。Evergreen 与 Fixed Version 两种分发模式的取舍、随包文件清单、UDF 生命周期见 [WebView2 官方分发文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md) 与 [UDF 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md)。

注册表探测模式（仅用于有明确离线安装策略时）：

```python
import winreg
WEBVIEW2_CLIENT = r"SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
def has_webview2() -> bool:
    locations = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node" + WEBVIEW2_CLIENT[len("SOFTWARE"):]),
        (winreg.HKEY_LOCAL_MACHINE, WEBVIEW2_CLIENT),
        (winreg.HKEY_CURRENT_USER, WEBVIEW2_CLIENT),
    )
    for hive, key_path in locations:
        try:
            with winreg.OpenKey(hive, key_path) as k:
                return True
        except OSError:
            pass
    return False
```

### 随包分发 Evergreen Runtime bootstrapper：别在 CI 联网现拉

**决定性的坑（实测）**：微软官方 `go.microsoft.com/fwlink` 下载链接（`?linkid=…`）现在多返回一个 **JS/HTML 中间页**，而不是直给 MZ 可执行文件——curl 直接拉到的不是 ~1.6MB 的 `MZ`，而是一个 `<!DOCTYPE html>` 网页。若在 CI 里写「运行时联网现拉 bootstrapper」的步骤，CI 会下到 HTML 而不是 bootstrapper，后续安装器打包或运行时安装都会失败。

**做法**：
- **随仓库分发一份已验证的 MZ bootstrapper**（先在本机拉一次、校验头字节为 `MZ`、大小合理，再提交进仓库的 `packaging/` 或同级目录），CI/构建时**只校验大小、不再联网拉取**；
- 若需离线静默安装，安装器（如 Inno Setup `[Run]`/`[Code]`）调用仓库里那份 `MicrosoftEdgeWebview2Setup.exe`。**该 bootstrapper 是 Windows 风格的 MS 安装器（MSI/bootstrapper 系），静默开关只认单斜杠**：`/silent /install /norestart`。写成 CLI 习惯的双横线 `--silent --install` **会静默 no-op**——安装器「执行成功」退出码 0、目标机实际没装上，直到开壳时才暴露为「窗口秒退/白屏」。Inno `Exec` 对参数写错**不报错**，所以装完必须**用上面那段注册表探测重探一次**（装前探、装后再探，两者都为真才算装上；单靠 `Exec` 的返回码或 `ewWaitUntilTerminated` 完成都不可信）；
- 校验手段：`Get-Item <path>` 的字节数落在合理区间（~1.5–1.7MB）+ 文件头 `MZ`，两者都通过才放行；避免被一个几 KB 的 HTML 假件骗过。

> 这是「构建环境隔离 + 静态校验」纪律的一个特例：把**外部网络依赖从构建期挪到仓库期**，构建期只做离线校验。

## pythonnet + pywebview（Windows Edge 模式）

Edge Chromium 模式底层依赖 pythonnet（.NET 互操作），其 `clr` 模块打包行为特殊：

- **hidden-import**：`clr`、`webview.platforms.edgechromium`、`webview.platforms.winforms`（平台后端按 `gui=` 名懒加载，须显式声明，否则 edgechromium 容器起不来）；
- **系统 DLL**：Python 3.13 + pythonnet 3.1+ 需补 `libffi-8.dll`（不是 ffi-8.dll）、`libcrypto-3-x64.dll`、`libssl-3-x64.dll`；路径以 `sys.base_prefix/DLLs` 查找为准（不同发行版可能无此目录，缺失应跳过而非硬编码），不写死 `Library/bin`；
- **.NET 互操作链的收集分工（别误判“没收集”）**：这条链由多个 hook 接力自动收集，前提是装了对应包的自带/贡献 hook——
  - `clr_loader` 包里的原生加载器 `ClrLoader.dll`（`clr_loader/ffi/dlls/<arch>/`）：由 `pyinstaller-hooks-contrib` 的 `hook-clr_loader.py` 在 Windows 上自动 `collect_dynamic_libs("clr_loader")`；
  - `Python.Runtime.dll`（.NET 运行时，`pythonnet/runtime/`）：由 contrib `hook-clr.py` 经 `importlib_metadata` 定位；
  - `webview/js`（JS 桥）+ `webview/lib`（WebView2 互操作 DLL + 三架构 `WebView2Loader.dll`）：由 webview 自带 hook 收集。

  实测（6.2.1 / PyInstaller 6.22.3，最简 spec 只给 `hiddenimports`、零显式 `collect_*` 调用）：上述 `ClrLoader.dll` / `Python.Runtime.dll` / `libffi-8.dll` / webview js 桥 / WebView2 互操作 DLL **全部自动落进 `_internal`**，冻结 EXE 真开 WebView2 窗口并请求本地服务（HTTP 200）。因此**默认不必显式 `collect_data_files("clr_loader")`**；仅当目标环境**没有** `pyinstaller-hooks-contrib`（或该 contrib 包版本过旧、缺 `hook-clr_loader.py`）时，才需手动补 `collect_data_files("clr_loader") + collect_dynamic_libs("clr_loader")`。
- **版本兼容**：pythonnet 3.0.x（Py 3.8–3.11）稳定；3.0.4+ 支持 3.12（实验性）；3.0.5+ 支持 3.13（需额外 DLL 处理）；
- **`--console` 必须**：`console=True` 显示启动日志、确认服务就绪；`console=False` 进程可能后台静默崩溃、用户无反馈。

打包检查清单：`--hidden-import clr` / `edgechromium` / `winforms` 齐备 + `--console` + DLL 诊断确认 libffi-8.dll 可达 + 无 Python 测试机验证 + Python 3.13 补 crypto/ssl DLL + **产物里 `_internal` 下递归能找到 `ClrLoader.dll`（`clr_loader/ffi/dlls/<arch>/`，amd64/x86）与 `webview/lib/` 的 WebView2 互操作 DLL**（缺一即运行时 `0x8007007E`，见下「原生壳降级纪律」）。

**DLL 审计要「递归 + 名称变体容差」，别只查顶层、别写死单一文件名**：`_internal/` 里第三方/共享 DLL 落在哪个深度、叫什么后缀随 PyInstaller 版本与 CI 环境变——本机 embeddable 发行版常是 `libssl-3-x64.dll` / `libcrypto-3-x64.dll`，而 GitHub runner 上同一收集结果常是 `libssl-3.dll` / `libcrypto-3.dll`（**无 `-x64` 后缀**）。因此核对「crypto/ssl 链是否收全」时用递归 `find`/`Get-ChildItem -Recurse` 且按**通配**匹配（`libssl-3*.dll`、`libcrypto-3*.dll`），先枚举实际落到的名字再判，而不是 grep 一个写死的全名——只查 `_internal` 顶层会把嵌套目录里的命中漏掉、误报「缺失」，写死单一变体会在另一种环境误报「缺另一变体」。

## 原生壳降级纪律（面向双击用户的交付硬规则）

**现象**：原生 WebView 壳比“开系统浏览器”多两层可失败环节——① 冻结环境缺 `.NET` 互操作链（`pythonnet`/`clr`/`clr_loader` 未收集齐），`import webview` 起容器即抛；② 目标机缺 **WebView2 运行时**（老 Win10 / 精简系统），窗口创建失败或首帧白屏后秒退。任何一层炸掉，双击用户看到的就是“窗口一闪没了”（#1078 一族）。

**纪律**：

1. **预检 + 降级**：入口在最外层先试 `import webview`（及 `pythonnet`），失败或目标机缺 WebView2 运行时（注册表探测 Evergreen 客户端键，见「Windows WebView2 运行时」节）时，**不闪退**，改走 `os.startfile(url)` 打开系统默认浏览器；`os.startfile` 是 Windows 专有，非 Windows 平台本就无此降级路径。
2. **降级后语义要对齐**：走浏览器分支时，若应用是“起后台服务再开窗口”的形态，须明确关窗/退出不一定停服务（浏览器分支没有窗口关闭钩子），或在文档里写明两种分支的生命周期差异，别让用户以为关浏览器=服务也停了。
3. **无头冒烟开关**：提供一个环境变量开关（如 `<APP>_NO_SHELL=1`）强制走浏览器分支、不弹窗口——CI/无显示环境冒烟与“壳不可用”两条路径都用它兜底，避免在无 GUI 的 runner 上卡在建窗。
4. **验收**：降级路径必须实测——人为制造 `.NET` 缺失（不收集 `clr_loader`）与 WebView2 运行时缺失两种环境，确认都落到浏览器而非闪退，且浏览器里 WebUI 仍可用。

> 实现要点：把「试 `import webview` + 探测 WebView2 运行时 + 缺则 `os.startfile` 回退」收敛进冻结入口 shim 的最外层（`main()` 之外）；无头冒烟用 `<APP>_NO_SHELL=1` 这条开关兜底，CI 与“壳不可用”两条路径共用。这样壳的缺失被挡在业务逻辑之前，任何一层炸掉都只退到浏览器、不闪退。

## 冻结构建中的静态资源与数据目录

PyInstaller 不会收集只在 URL 中引用、未落本地的文件——本地资源用 `--add-data` 收进产物。可写数据与只读资源必须分开：

```python
import sys, os
from pathlib import Path
if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(sys._MEIPASS)                      # 只读资源
    DATA_DIR = Path(sys.executable).parent                 # 可写数据：默认 EXE 同级（安装位置用户自定义）
    # 若装到只读目录导致写入失败，才改用（需 import os）：DATA_DIR = Path(os.environ["APPDATA"]) / "YourApp"
else:
    RESOURCE_DIR = Path(__file__).resolve().parent
    DATA_DIR = RESOURCE_DIR
STATIC_DIR = RESOURCE_DIR / "src" / "static"
DB_PATH = DATA_DIR / "data" / "app.db"
```

Windows 上 `--add-data` 分隔符是 `;`，macOS/Linux 是 `:`。更多路径坑按 [PyInstaller 运行时信息](https://pyinstaller.org/en/stable/runtime-information.html) 说明处理。

## onefile 中的 sidecar 子进程

只有确有隔离/重启需求时才用子进程。onefile 模式 `sys.executable` 指向 EXE 本身，子进程可用特殊参数让 EXE 以子模式重入起服务。开窗前先轮询健康端点，窗口关闭时在 `finally` 终止子进程。**冒烟必须验证 sidecar 业务健康端点**：主 HTTP 服务 200 时 sidecar 完全可能已死（假绿）。

## 窗口视觉质检

打包后对真实 EXE 的 pywebview 原生窗口做视觉质检（用 pywebview-mcp 驱动真实窗口截图/点击/`evaluate_js` 断言），`debug=True` 只开人看的 DevTools、给不了可断言值。通用冒烟与防假绿按本节步骤自建。

**冻结窗口的图标来源（别以为"冻结后窗口就没图标"，也别把 `icon=` 指向源文件）**：WinForms 后端（`edgechromium`/`winforms`）在建窗时解析图标——若没给 `icon=`（或给的路径在冻结态 `isfile` 为假），它会用 `ExtractIconW(..., sys.executable, 0)` **自动抽取 EXE 自身的资源图标**作为窗口/任务栏图标（本机 6.2.1 `platforms/winforms.py` 实测：先 `if icon and isfile(icon): Icon(icon)`，否则走 `ExtractIconW(sys.executable,0)`）。因此**只要 spec 给 EXE 设了 `icon=xxx.ico`，冻结窗口的任务栏/标题栏就自动是那个图标，无需在 `create_window` 再传**。反过来，若显式 `create_window(icon=...)` 传的是**构建机上的源路径**，冻结运行态该路径通常不存在（`sys._MEIPASS` 内没有源目录），`isfile` 为假会静默回退到 EXE 图标——要显式指定图标须指向 `_MEIPASS` 内**确实收进产物**的 `.ico`。

> 通用打包能力（模式选择、命令、spec/hook、版本元数据、路径、排错、冒烟、Inno Setup 安装包、签名与跨平台）按 [PyInstaller 官方文档](https://pyinstaller.org/en/stable/) 取舍。本文只覆盖 pywebview 这一层。

## spec 收集写法：helper 函数，不要用 collect_* kwargs（PyInstaller 6.22.3 实测）

用 `.spec` 驱动构建时，收集指令**必须**通过 `PyInstaller.utils.hooks` 的 helper 函数、把结果赋给 `Analysis` 的 `datas=` / `hiddenimports=` 参数：

```python
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
a = Analysis(['src/main.py'],
             hiddenimports=(['clr', 'webview.platforms.winforms',
                             'webview.platforms.edgechromium']
                            + collect_submodules('your_app')),
             datas=collect_data_files('your_app'))
```

**头号陷阱**：把 `collect_submodules=[...]` / `collect_data=[...]` 当作 `Analysis()` 的 kwargs 直接传，在 PyInstaller 6.22.3 会被 `**_kwargs` **静默吞掉**——构建"成功"（exit 0）但零收集，运行时才报 `ModuleNotFoundError` / 数据缺失。写 `.spec` 时禁止这两种 kwargs 形态。

## 生产级打包工程参考（StellarHub packaging 源码级）

`examples/StellarHub/packaging/` 是一套完整的 pywebview 桌面应用打包工程（onedir + Inno Setup 安装包 + 便携 zip + 反杀软误报），以下是本技能前述纪律之外的**源码级增量**，按需取用。

**① spec 的精准 excludes（比"排除整个库"更稳）**：StellarHub.spec 的 `excludes` 除常规的非 Windows 后端（`webview.platforms.qt/gtk/cocoa/cef`）、tkinter、测试库外，有两条值得照搬：`excludes=['pygments.formatters.img']`（Pygments 的可选图片 formatter 会 import Pillow，进而触发 PyInstaller 收集**全部 PIL 插件**；只排除该 formatter 而非整个 PIL，既瘦包又保留业务用 Pillow 的能力）；`excludes=['PIL._avif', 'PIL.AvifImagePlugin']`（AVIF 编解码器约 7.9 MB，图标只用 PNG/ICO/WebP 时纯属浪费）。**纪律**：exclude 要精确到触发链上的那个模块，别一刀切排掉业务可能用的整个库。

**② pythonnet 便携版的 `exe.config`**：冻结包若经 zip 分发、用资源管理器解压后每个文件带"来自互联网"标记，.NET Framework 会拒绝加载 `Python.Runtime.dll`（报 `Failed to resolve Python.Runtime.Loader.Initialize`）。解法：随 EXE 放 `StellarHub.exe.config`，内容仅 `<loadFromRemoteSources enabled="true"/>`（微软 documented switch），由 build 脚本在 PyInstaller 之后 `Copy-Item` 过去（PyInstaller 的 `EXE()` 不生成它）。纯 CPython 应用不需要；**用 pythonnet/CLR 且发便携版必加**。

**③ 应用 manifest 声明**：`StellarHub.manifest` 由 spec 的 `EXE(manifest=...)` 注入，声明四件事——`asInvoker`（普通用户启动，管理员是应用内选项）、Win7–11 的 `supportedOS`（避免 Windows 兼容垫片）、`dpiAware=true`（与 pywebview 运行时 `SetProcessDPIAware` 一致，避免首帧 DPI 跳变）、`longPathAware=true`（清理器/存储统计遍历深目录）。冻结态这些声明比运行时补更可靠。

**④ 资源全代码生成、仓库无二进制素材**：`make_assets.py`（`:1` 起）用 PIL 从**同一个 tray logo** 画出全部素材——`.ico`（委托 `stellarhub.tray.make_icon_image`，16–40px 手工调小图）、Inno 向导大图/小图/背景各 5 种 DPI 尺寸（来自 Inno Setup 帮助的缩放表）、`version_info.txt`（PE 版本资源）、`project_stats.json`（统计源码字节数供"关于"页显示，因为安装版不带 .py 没法现场数）。深空背景用固定 `random.Random(seed)` 保证可复现（`_space` `:33`/`wizard_back` `:109`），轨道线 2× 超采样再缩放。**纪律**：资源由代码生成可避免二进制素材在多处不同步。

**⑤ build.ps1 的两个工程陷阱**：其 `Run` 函数（`:34` 起）用 `Start-Process -RedirectStandardOutput/-RedirectStandardError` 把每步输出写文件，**刻意不走管道**——注释写明"测试故意留下的 ping 子进程会占住管道，构建永远不结束"；且读 `$p.Handle` 才保留退出码（Windows PowerShell 特性）。另一个：先 `unittest discover` 全过才继续（`never package a broken engine`），见该脚本第 2 步。

**⑥ 反杀软误报的 bootloader 验证**：StellarHub 重编译 PyInstaller bootloader 后，用 `check_bootloader.py` 下载官方 wheel 比 SHA256 证明编译没被静默回退——完整手法见 [PyInstaller 故障排除](../../pyinstaller/references/07-troubleshooting.md) 的「编译完必须验证」节。

> 便携版 marker、自更新协议（`/SELFUPDATE` + `--warm`）、WebView2 官网现拉 vs 随包分发的取舍见 [Inno Setup 安装包](../../pyinstaller/references/09-installer-innosetup.md) 的「进阶机制」节。

## 入口加固：双击用户防"闪退"（真实事故沉淀）

面向双击用户的交付，冻结入口必须加保护壳（真实事故沉淀：默认端口 8765 被容器类常驻软件占用 → `address is already in use` → Exit(1) → 控制台毫秒关闭，用户只见"闪退"）：

1. **端口回退**：无参启动（双击场景）先探测默认端口，被占则自动改用下一个空闲端口并把 `--port <free>` 传给应用 CLI；
2. **崩溃可见化**：所有失败路径写 `webui-errors.log`（EXE 同级 + `%LOCALAPPDATA%\<App>\` 兜底），交互终端下 `pause` 等用户按键——**绝不让窗口静默消失**；
3. **冒烟加两条**：无参数启动路径 + 端口被占场景（起一个占位进程 hold 默认端口再验回退）。

最小入口壳（放冻结入口 `main()` 最外层）：

```python
import socket, sys, traceback
from datetime import datetime
from pathlib import Path

def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port)); return True
        except OSError:
            return False

def main() -> None:
    try:
        # 端口回退: 无参启动(双击) 先探测默认端口,被占则换下一个空闲端口
        if not sys.argv[1:] and not _port_free(8000):
            for cand in (8001, 8002, 8003):
                if _port_free(cand):
                    sys.argv += ["--port", str(cand)]
                    break
        app_main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            (Path(sys.executable).parent / "webui-errors.log").open("a", encoding="utf-8").write(
                f"exit({exc.code}) at {datetime.now().isoformat()}\n")
        raise
    except BaseException:
        log = Path(sys.executable).parent / "webui-errors.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"crash at {datetime.now().isoformat()}\n" + traceback.format_exc())
        traceback.print_exc()
        if sys.stdin is not None and sys.stdin.isatty():
            input("Press Enter to close...")
        raise SystemExit(1)
```

要点：`pause` 仅在 `sys.stdin.isatty()`（真终端）时执行，避免挂起 CI 管道；日志双写（EXE 同级 + `%LOCALAPPDATA%\<App>\` 兜底）防安装目录只读；无参数（双击）路径必须走同一个壳。

## 构建环境隔离与产物落点

> 按时间序走；前面一步没过不要进下一步。症状与根因距离远的两类错误（`WinError 5/32`、`EndUpdateResource failed (5)`）就出在这条链上。

1. **静态校验先行**：清单、边界一致性、托盘帧、启动遮罩、设置页、代码健康度全过才允许出包。
2. **版本三处同步 + 单一构建入口**：统一走 `source_guard.py build` 之类的入口（校验→版本同步→打包），不裸跑打包脚本。
3. **构建输出指向带时间戳的全新临时目录**：避开 Defender 实时防护与文件占用；复用旧 `dist/` 容易撞上残留进程。
4. **安装包先落临时区再拷回仓库**：直接写 `installer/` 易报 `EndUpdateResource failed (5)`。
5. **退出路径必须优雅**：`closing` → `destroy()` → 进程自然退出；禁止 `taskkill` 硬杀作为常规手段——否则 `_internal/` 里的 DLL 被占用，下次构建报 `PermissionError: [WinError 5] 拒绝访问`（同类症状也常见 `WinError 32`）。
6. **安装到当前用户目录**：免管理员权限；可写数据按冻结态路径规则放 EXE 同级。

**占用态实测记录（6.22.3 / Py 3.13 / onedir）**：首次构建成功 → 运行 EXE 占住 `dist/` → 原目录重建 **1 秒失败**，traceback 为 `PermissionError: [WinError 5] 拒绝访问：...\_internal\clr_loader\ffi\dlls\amd64\ClrLoader.dll` → 写停止标记让进程 `destroy()` 后 `os._exit(0)` 退出 → 同目录重建成功。诊断时先看进程是否还活着，别先怀疑 spec。

## 打包运行时排障三症状（issue #1071/#1078/#1245）

> 现象离根因远，按下面顺序逐条对照，别先怀疑 spec。

1. **EXE 旁多出 `<app>.exe.WebView2` 目录**（#1071）：WebView2 用户数据目录默认落在 EXE 旁；若目标是免管理员安装到只读目录，源码里**显式设 `webview.start(storage_path=...)`** 指向用户可写目录（`%LOCALAPPDATA%\<App>`），冻结态拿不到应用名时更要显式指定（该参数 v6.1+ 支持，见 01 版本差异表；**注意 `storage_path` 是 `webview.start()` 的专属参数，`create_window()` 不接收它**——本机 6.2.1 签名实测：`create_window` 与 `Window.__init__` 均无此形参，按“建窗时设”的直觉传参会 `TypeError`，只能在 `webview.start(storage_path=...)` 处指定）。
2. **`WebView2Loader.dll` 加载失败 0x8007007E**（#1078）：多为 `Path` 环境变量顺序问题、arm64/x64 架构错配，或用 Microsoft Store 版 Python 起冻结包。查 `os.environ['Path']` 与 `edgechromium.py` 的 DLL 加载顺序，确认目标机架构与构建架构一致。
3. **Vite/Vue 前端打包**（#1245）：开发期 `create_window` 指向 vite dev URL；发布期先 `vite build` 把 `dist/` 打进包，用相对路径让 pywebview 自动起内置 HTTP server（相对 URL 默认走 server，`file://` 需显式启用 `ALLOW_FILE_URLS`）。

> 状态标注：症状 1 的 `storage_path` 参数在 01 版本表与本机 6.2.1 有据；症状 2/3 为 issue 一手定性，**未本机复现**，落地时以目标机实测为准。

## 交付验收清单（pywebview 补充）

- [ ] onedir 产物 `dist/<App>/<App>.exe` + `_internal/` 成对存在；
- [ ] `--hidden-import clr` / `winforms` / `edgechromium` 齐备，DLL 诊断确认 `libffi-8.dll` 可达（Py 3.13 另需 crypto/ssl DLL）；
- [ ] 无参（双击等价）启动冒烟通过；端口被占时回退提示可见；
- [ ] 关窗后进程退出、端口释放（`netstat -ano | findstr :<port>` 无监听）；
- [ ] 构建前确认无上次 EXE 残留进程；占用态重建报 `WinError 5/32` 时先走优雅退出而非改 spec；
- [ ] `webview.start(storage_path=...)` 已显式设置，EXE 旁无意外 WebView2 目录；
- [ ] 安装包先进临时区再回拷（`EndUpdateResource failed (5)` 的规避动作已落地）；
- [ ] 卸载后 `{app}` 无残留（卸载前先停常驻子进程）。
