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
--collect-all fasthtml        # FastHTML 应用时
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
