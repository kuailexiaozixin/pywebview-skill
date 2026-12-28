# 开源社区案例解读 · WebView2 离线分发与打包排除

> 社区案例中 WebView2 运行时离线分发、打包期精准排除、安装资源生成，以及便携构建、版本门禁与发版前桌面自检的做法。打包纪律见 [打包与冻结](../../官方案例解读/07-打包与冻结.md)。

## WebView2 运行时离线分发

`KLinePlayground` 的 [`installer_source/setup.py`](../KLinePlayground/installer_source/setup.py) 解决目标机缺少 WebView2 运行时的问题：`get_webview2_version` 查 `SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-...}`（兼容 `WOW6432Node` 的 32/64 位视图），读 `pv` 值并排除 `"0.0.0.0"`；`main_install` 先查版本，有则跳过，无则调用 `install_webview2()` 从同目录取 `MicrosoftEdgeWebview2Setup.exe`（随仓库分发的 Evergreen 离线安装器，`get_resource_path` 兼容冻结态），装后再查一次版本复验。

与在线拉取方案（如 [`StellarHub.iss`](../StellarHub/packaging/StellarHub.iss) 的 `NeedsWebView2` 检查从 Microsoft 在线下 bootstrapper）相比，随包离线 exe 包体更大但无需联网，在线拉取包小但依赖网络；取舍取决于目标部署环境。两种路线的官方依据见 [WebView2 官方分发文档](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)。

## 打包期精准排除与资源生成

`PPX` 的 [`packaging/spec.py`](../PPX/ppx_py/packaging/spec.py) 以 `create_entry` 生成入口、`create_spec` 按平台生成 spec：Linux 用 `EXE(... a.binaries, a.datas ...)` onefile，Windows/macOS 用 `EXE(exclude_binaries=True)` + `COLLECT` onedir，macOS 再加 `BUNDLE`；`datas` 收前端产物与配置，`hiddenimports` 收业务模块。其 `excludes=['pygments.formatters.img']` 而非排除整个 PIL 是精准排除的范例——Pygments 的图片 formatter 会间接触发收集全部 PIL 插件，只排除该 formatter 既瘦包又保留业务用 Pillow 的能力；不用的编解码器同样按名精排（`StellarHub` 的 spec 即 `excludes` 含 `PIL._avif`/`PIL.AvifImagePlugin` 省掉 AVIF 编解码器）。

`commands/dev` 的进程管理可作同时拉起前端 dev server 的范式：`_wait_for_port` 用 `socket.create_connection(('127.0.0.1', port), 0.2)` 轮询并借 `process.poll()` 检测提前退出，`_stop` 在 Windows 用 `taskkill /PID /T /F` 杀进程树、Unix 用 `os.killpg` 先 SIGTERM 后超时 SIGKILL。`commands/icon.generate_icons` 则校验源图正方形且不小于 512、以 LANCZOS 缩放 1024、生成 png/ico（多尺寸）/icns 并逐个校验非空后 `os.replace` 原子落盘。

## 便携构建、版本门禁与桌面自检

除「排除什么」，社区案例还示范了「如何把交付物做到可复现、可校验、可门禁」。

`WatermarkRemover-AI` 的 [`scripts/build_windows.py`](../WatermarkRemover-AI/scripts/build_windows.py) 是「版本化便携构建 + 内嵌运行时 + 原生启动器」的完整范本，区别于普通 PyInstaller 一键出包：

- **版本三重校验**：`ROOT/VERSION` 与 `ui/config.json` 的 version 必须一致，不一致直接 `SystemExit`；产物名 `WatermarkRemover-AI-<version>-windows-x64-<backend>` 把版本与后端写进文件名。
- **内嵌私有 Python 运行时**：把独立 `python/python.exe` 装进产物目录，写 `python{major_minor}._pth`（`python{major_minor}.zip`/`.`/`..`/`Lib/site-packages`/`import site`）锁定导入路径，再以 `pip install pip==26.2.1` + `pip install --isolated torch==2.14.0 torchvision==0.29.0`（`--index-url` 指向 PyTorch 的 CPU/cu126 轮子源）装入与 UI 解耦的固定版本；装完即跑两道内嵌 Python 冒烟验证——`pip check` 查依赖一致性、`python -c "import remwm, webview; from PySide6 import QtWebEngineWidgets"` 查关键模块可导入，再写 `installed-packages.txt` 全量 `pip freeze --all` 快照；`runtime_inputs()` 声明全部安装输入，`validate_refresh()` 在任何一项变化时拒绝 `--refresh-app`（防在已构建目录里热替换运行时）。
- **C# 原生启动器**：`packaging/Launcher.cs`（`__VERSION__` 占位替换为真实版本）经 `csc.exe`（`/target:winexe /platform:x64 /reference:System.Windows.Forms.dll`）编译成 `WatermarkRemover-AI.exe` 作双击入口去拉起内嵌 Python，编完即 `source.unlink()` 不留 .cs；`portable.flag` 标记「设置/日志/模型缓存放 `data/`」；`build-info.json` 除版本与后端外还记录 `python` 运行时信息、`runtime_inputs`、`source_commit`（`git rev-parse HEAD`）与 `source_dirty`（`git diff --ignore-space-at-eol` 判脏），产物可溯源到精确提交。
- **可校验归档**：`ZIP_DEFLATED`（level 6）打包，归档时剔除 `data/`、`__pycache__` 与 `python/Scripts`（运行时产物不进包）；写 `.<zip>.sha256` 侧车文件（`<digest>  <name>`）供分发前校验。

`AutoRewarder` 用**双 spec** 覆盖标准与便携两种交付：`AutoRewarder.spec`（标准，onedir）`EXE(exclude_binaries=True)` + `COLLECT`；`AutoRewarder_Portable.spec`（便携，onefile）`EXE` 内联 `a.binaries`/`a.datas`、无 `COLLECT`、`runtime_tmpdir=None`。两者共用 `hidden_imports`（按平台补 `pystray._win32`/`PySide6`/`gi`）并都经 `a.datas = [...]` 后置列表推导剔除 `assets/screenshots`（避免把占位截图打进包）；标准版额外 `copy_metadata('gdown')`+`copy_metadata('nlpaug')` 保留包元数据，便携版只 `collect_data_files('nlpaug')`。

`littodoo` 的 [`scripts/package-windows.py`](../littodoo/scripts/package-windows.py) 走**另一极端**：13 行脚本，不 PyInstaller、不出 exe，只把 `windows/` 与共享 `src/ui.html` 打进 `dist/Littodoo-Windows.zip` 供「带 Python 的机器跑源码」——是「便携源码分发」而非「冻结二进制分发」的模型，与上面两者对照即可看出三种交付重量级的取舍。

`WatermarkRemover-AI` 的 [`scripts/check_desktop.py`](../WatermarkRemover-AI/scripts/check_desktop.py) 是发版前的**桌面自检**：在进程内拉起真实本地桌面页 + 资源 + 配置 + API 桥跑一遍（区别于 [`check_webview.py`](../WatermarkRemover-AI/scripts/check_webview.py) 的最小桥接探针），并把探针配置写进 `tempfile.TemporaryDirectory`（重定向 `remwmgui.CONFIG_FILE`），使看门狗超时终止探测时也不会把探针设置污染进用户真实配置；以 `threading` + finished 事件等待结果。它把「窗口真的渲染了吗、桥真的通了没」的验收前移到构建/发版门禁。
