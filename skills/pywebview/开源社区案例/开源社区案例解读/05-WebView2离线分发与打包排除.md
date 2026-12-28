# 开源社区案例解读 · WebView2 离线分发与打包排除

> 社区案例中 WebView2 运行时离线分发、打包期精准排除与安装资源生成的做法。打包纪律见 [打包与冻结](../../官方案例解读/10-打包与冻结.md)。

## WebView2 运行时离线分发

`KLinePlayground` 的 [`installer_source/setup.py`](../KLinePlayground/installer_source/setup.py) 解决目标机缺少 WebView2 运行时的问题：`get_webview2_version` 查 `SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-...}`（兼容 `WOW6432Node` 的 32/64 位视图），读 `pv` 值并排除 `"0.0.0.0"`；`main_install` 先查版本，有则跳过，无则调用 `install_webview2()` 从同目录取 `MicrosoftEdgeWebview2Setup.exe`（随仓库分发的 Evergreen 离线安装器，`get_resource_path` 兼容冻结态），装后再查一次版本复验。

与在线拉取方案（如 [`StellarHub.iss`](../StellarHub/packaging/StellarHub.iss) 的 `NeedsWebView2` 检查从 Microsoft 在线下 bootstrapper）相比，随包离线 exe 包体更大但无需联网，在线拉取包小但依赖网络；取舍取决于目标部署环境。两种路线的官方依据见 [WebView2 官方分发文档](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)。

## 打包期精准排除与资源生成

`PPX` 的 [`packaging/spec.py`](../PPX/ppx_py/packaging/spec.py) 以 `create_entry` 生成入口、`create_spec` 按平台生成 spec：Linux 用 `EXE(... a.binaries, a.datas ...)` onefile，Windows/macOS 用 `EXE(exclude_binaries=True)` + `COLLECT` onedir，macOS 再加 `BUNDLE`；`datas` 收前端产物与配置，`hiddenimports` 收业务模块。其 `excludes=['pygments.formatters.img']` 而非排除整个 PIL 是精准排除的范例——Pygments 的图片 formatter 会间接触发收集全部 PIL 插件，只排除该 formatter 既瘦包又保留业务用 Pillow 的能力；另有 `excludes=['PIL._avif', 'PIL.AvifImagePlugin']` 排除未使用的 AVIF 编解码器。

`commands/dev` 的进程管理可作同时拉起前端 dev server 的范式：`_wait_for_port` 用 `socket.create_connection(('127.0.0.1', port), 0.2)` 轮询并借 `process.poll()` 检测提前退出，`_stop` 在 Windows 用 `taskkill /PID /T /F` 杀进程树、Unix 用 `os.killpg` 先 SIGTERM 后超时 SIGKILL。`commands/icon.generate_icons` 则校验源图正方形且不小于 512、以 LANCZOS 缩放 1024、生成 png/ico（多尺寸）/icns 并逐个校验非空后 `os.replace` 原子落盘。
