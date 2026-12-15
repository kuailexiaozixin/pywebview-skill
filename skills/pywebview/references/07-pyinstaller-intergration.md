# PyInstaller 打包集成（pywebview 专属）

> 本文只讲 **pywebview 应用打包成 EXE 时专属**的注意事项——后端 hidden-import、WebView2 运行时、pythonnet、冻结构态的资源/数据路径、onefile sidecar、窗口视觉质检。
> 通用的 PyInstaller 打包知识（onefile/onedir 取舍、命令参数、spec、hook、version_info、路径适配、冒烟脚本、Inno Setup 安装包制作、跨平台矩阵）按 [PyInstaller 官方文档](https://pyinstaller.org/en/stable/)（[模式选择](https://pyinstaller.org/en/stable/usage.html#onefile-and-onedir)、[spec](https://pyinstaller.org/en/stable/spec-files.html)、[hook](https://pyinstaller.org/en/stable/hooks.html)、[运行时路径](https://pyinstaller.org/en/stable/runtime-information.html)）与 [Inno Setup 官方文档](https://jrsoftware.org/ishelp/) 取舍，本文只展开 pywebview 专属层。

## 打包模式：onedir 为准

工程上推荐 `--onedir`：onefile 每次启动都要解压到临时目录（`_MEIxxxxxx`）、启动慢、难排查；onedir 不解包、启动快、依赖可见。代价是产出散文件夹——故再用 **Inno Setup** 做成安装包、安装位置由用户自定义（安装包要点见下文与 PyInstaller 官方 Inno Setup 集成说明）。onefile 仅作用户明确要单文件时的备选。

误报归因：标准 PyInstaller 的 onefile/onedir 误报率无显著差异，真正诱因是 UPX 压缩、未签名、默认 bootloader 签名。故加 `--noupx`，分发前用 `signtool` 签名（含时间戳）；不要把"onedir 误报少"当因果。

## 打包入口与时序

用冻结感知入口模板（`templates/web-desktop-packaged/src/main.py.tmpl`）：资源目录指向 `sys._MEIPASS`（只读），可写数据默认放 `sys.executable` 同级（EXE 旁）——安装位置由用户自定义、默认可写，程序数据一体、可整体搬移；仅当用户把程序装进只读目录时才改用 `%APPDATA%`。时序：先启动 Web 服务、绑定 `127.0.0.1`、等 HTTP 就绪再开窗；uvicorn `reload=False`；打包默认 `debug=False`（除非明确要 DevTools）。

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

Windows 上 pywebview 默认走 Edge WebView2。目标机若无 WebView2 Runtime，交付说明要给出微软 Evergreen Runtime 安装方式。**不要在用户不知情时静默安装软件**；是否随包捆绑、来源与许可都写进交付文档，无离线需求时优先引导用户装官方件。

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
            with winreg.OpenKey(hive, key_path):
                return True
        except OSError:
            pass
    return False
```

## pythonnet + pywebview（Windows Edge 模式）

Edge Chromium 模式底层依赖 pythonnet（.NET 互操作），其 `clr` 模块打包行为特殊：

- **hidden-import**：`clr`、`webview.platforms.edgechromium`、`webview.platforms.winforms`；
- **系统 DLL**：Python 3.13 + pythonnet 3.1+ 需手动补 `libffi-8.dll`（不是 ffi-8.dll）、`libcrypto-3-x64.dll`、`libssl-3-x64.dll`；路径以 `sys.base_prefix` 递归查找为准，不硬编码 `Library/bin`；
- **版本兼容**：pythonnet 3.0.x（Py 3.8–3.11）稳定；3.0.4+ 支持 3.12（实验性）；3.0.5+ 支持 3.13（需额外 DLL 处理）；
- **`--console` 必须**：`console=True` 显示启动日志、确认服务就绪；`console=False` 进程可能后台静默崩溃、用户无反馈。

打包检查清单：`--hidden-import clr` / `edgechromium` / `winforms` 齐备 + `--console` + DLL 诊断确认 libffi-8.dll 可达 + 无 Python 测试机验证 + Python 3.13 补 crypto/ssl DLL。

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

## 入口加固：双击用户防"闪退"（真实事故沉淀）

面向双击用户的交付，冻结入口必须加保护壳（nanobot 0.5.0 真实翻车：8765 被 Docker Desktop 占用 → `address is already in use` → Exit(1) → 控制台毫秒关闭，用户只见"闪退"）：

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
        # 端口回退: 无参启动(双击)先探测默认端口,被占则换下一个空闲端口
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

1. **EXE 旁多出 `<app>.exe.WebView2` 目录**（#1071）：WebView2 用户数据目录默认落在 EXE 旁；若目标是免管理员安装到只读目录，源码里**显式设 `webview.start(storage_path=...)`** 指向用户可写目录（`%LOCALAPPDATA%\<App>`），冻结态拿不到应用名时更要显式指定（该参数 v6.1+ 支持，见 01 版本差异表）。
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
