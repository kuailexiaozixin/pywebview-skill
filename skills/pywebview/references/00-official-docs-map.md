# 官方文档导航：按工作流阶段逐一索引

> 本技能随附两份官方文档快照，**本文件只做导航、不复制其内容**：`docs/Microsoft Edge WebView2 Runtime/`（微软官方 WebView2 文档，经 `sync_upstream.py` 三段式同步）与 `pywebview/docs/`（pywebview 官方文档，随 pywebview-core 快照同步）。SKILL.md 的「使用工作流 SOP」是主线，本文件按同一阶段顺序把每份文档在对应阶段逐一列出——**问题 → 该读哪个文件**，每个文件只出现一次。正文里引用的 `references/`、`examples/解读/` 是本技能自研增量，只记官方文档未覆盖的实测与源码级判断。

## 阶段 0 · 需求分析

- [pywebview 是什么、用系统引擎、各平台引擎与窗口矩阵](../pywebview/docs/README.md)
- [pywebview 概览与设计取向（轻量、不打包浏览器）](../pywebview/docs/guide/README.md)
- [四种应用骨架决策、业务逻辑放哪](../pywebview/docs/guide/architecture.md)
- [WebView2/WebKit/QtWebEngine 特性与版本矩阵](../pywebview/docs/guide/web_engine.md)
- [WebView2 可用的浏览器特性总览](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/browser-features.md)
- [WebView2 功能与 API 全景](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md)

## 阶段 1 · 环境与依赖

- [各平台依赖安装](../pywebview/docs/guide/installation.md)
- [WebView2 入门教程索引](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/get-started.md)
- [Win32 原生宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/win32.md)
- [WinForms 宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winforms.md)
- [WinUI 宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winui.md)
- [WinUI2 宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winui2.md)
- [WPF 宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/wpf.md)
- [HoloLens2 宿主入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/hololens2.md)
- [Evergreen/Fixed 运行时分发、随包文件](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)
- [常青版与定版运行时对比](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/evergreen-vs-fixed-version.md)
- [机器环境准备（预览通道/运行时）](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/machine-setup.md)
- [Win32 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/win32.md)
- [WinForms 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winforms.md)
- [WPF 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/wpf.md)
- [WinUI2/UWP 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winui2-uwp.md)
- [WinUI3/Windows App SDK 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winui3-windows-app-sdk.md)
- [HoloLens2/Unity 平台指南](../docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/hololens-2-unity.md)

## 阶段 2 · 骨架与最小可运行

- [create_window 最小用法、多窗口、事件、js_api 起步](../pywebview/docs/guide/usage.md)
- [WebView2 API 参考入口](../docs/Microsoft%20Edge%20WebView2%20Runtime/webview2-api-reference.md)

## 阶段 3 · js_api Controller

- [跨域 js_api 规则、origin 匹配、redirect](../pywebview/docs/guide/interdomain.md)
- [宿主对象注入 JS 的做法](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/hostobject.md)
- [从 JS 调 WinRT](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/winrt-from-js.md)
- [WinRT/JS 类型转换](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/winrt-js-conversion.md)
- [网页与原生互操作总览](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/communicate-btwn-web-native.md)

## 阶段 4 · 桥接通信

- [JS 侧开发要点](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/javascript.md)

## 阶段 5 · 生命周期与事件

- [导航事件标准时序、navigation ID](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/navigation-events.md)
- [进程崩溃/退出的事件处理](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-related-events.md)
- [iframe/frame 的处理](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/frames.md)

## 阶段 6 · 线程模型

- [UI 线程消息泵、reentrancy、deferral、禁阻塞](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)
- [CoreWebView2Environment/Controller 核心对象](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/environment-controller-core.md)

## 阶段 7 · 安全

- [pywebview 三层安全模型](../pywebview/docs/guide/security.md)
- [视网页为不可信、拒泛型代理、按 origin 收权](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)
- [数据隐私](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/data-privacy.md)
- [基本认证](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/basic-authentication.md)
- [清除浏览数据](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/clear-browsing-data.md)

## 阶段 8 · 内容与 DOM

- [pywebview DOM API 用法](../pywebview/docs/guide/dom.md)
- [加载本地内容](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/working-with-local-content.md)
- [静态内容托管](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/static.md)
- [打印](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/print.md)
- [自定义右键菜单](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/context-menus.md)
- [自定义 UI](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/customize-ui.md)

## 阶段 9 · 自动化测试

- [Playwright 驱动 WebView2](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/playwright.md)
- [WebDriver 驱动 WebView2](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webdriver.md)
- [调试总览](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug.md)
- [DevTools 调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-devtools.md)
- [Visual Studio 调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-visual-studio.md)
- [VS Code 调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-visual-studio-code.md)
- [远程调试总览](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging.md)
- [桌面端远程调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-desktop.md)
- [HoloLens 远程调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-hololens.md)
- [Xbox 远程调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-xbox.md)
- [CDP 协议用法](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)

## 阶段 10 · 打包与分发

- [PyInstaller/cx_Freeze 冻结要点](../pywebview/docs/guide/freezing.md)
- [自托管内容](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/self-hosting.md)
- [发布到 UWP 商店](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/publish-uwp-app-store.md)
- [部署示例索引](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/deployment-samples.md)
- [VS installer 部署示例](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentvsinstallersample.md)
- [WiX Burn 部署示例](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentwixburnbundlesample.md)
- [WiX 自定义动作示例](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentwixcustomactionsample.md)

## 阶段 11 · 调试与排障

- [pywebview 调试模式与日志](../pywebview/docs/guide/debugging.md)
- [pywebview 高频问题](../pywebview/docs/guide/faq.md)
- [pywebview 版本破坏性变更](../pywebview/docs/guide/migration.md)
- [pywebview 完整 API 签名与返回值](../pywebview/docs/api/README.md)
- [性能瓶颈定位、启动/内存/CPU 优化](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/performance.md)
- [SDK/Runtime 版本、特征检测](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/versioning.md)
- [WebView2 进程组、renderer、UDF 关系](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md)
- [平台组件](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/platform-components.md)
- [Win32 API 约定](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/win32-api-conventions.md)
- [窗口化 vs 可视化承载](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/windowed-vs-visual-hosting.md)
- [多 profile 支持](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/multi-profile-support.md)
- [用户数据文件夹位置/生命周期/清理](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md)
- [终端用户 FAQ](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/end-user-faq.md)
- [浏览器特性开关](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/webview-features-flags.md)
- [WebView2 开发最佳实践总纲](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/developer-guide.md)
- [设置预览通道](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/set-preview-channel.md)
- [预发布测试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/prerelease-testing.md)
- [拦截/覆盖网络请求（low-level 最后手段）](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webresourcerequested.md)

## 参考与追溯（非主线步骤）

随版本演变或按主题随时查，不属"环境→编码→打包→排障"的时间线步骤：

- [WebView2 文档总入口](../docs/Microsoft%20Edge%20WebView2%20Runtime/index.md) · [WebView2 示例索引](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/index.md) · [联系方式](../docs/Microsoft%20Edge%20WebView2%20Runtime/contact.md)
- WebView2 示例：[WinUI3](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2-winui3-sample.md) · [UWP](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2_sample_uwp.md) · [API](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2apissample.md) · [浏览器](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2browser.md) · [WinComp](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2samplewincomp.md) · [WinForms 浏览器](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2windowsformsbrowser.md) · [WPF 浏览器](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2wpfbrowser.md) · [CDP 扩展](../docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2cdpextensionwpfsample.md)
- pywebview 版本公告：[索引](../pywebview/docs/blog/README.md) · [v3](../pywebview/docs/blog/pywebview3.md) · [v5](../pywebview/docs/blog/pywebview5.md) · [v6](../pywebview/docs/blog/pywebview6.md)
- pywebview 贡献/示例：[贡献指南](../pywebview/docs/contributing/README.md) · [提 bug](../pywebview/docs/contributing/bug_reporting.md) · [库开发](../pywebview/docs/contributing/development.md) · [文档贡献](../pywebview/docs/contributing/documentation.md) · [捐赠](../pywebview/docs/contributing/donating.md) · [发版](../pywebview/docs/contributing/release.md) · [示例文档索引](../pywebview/docs/examples/README.md)

**版本变更追溯**：WebView2 的逐版本变更记录（`docs/Microsoft Edge WebView2 Runtime/release-notes/` 下按 SDK / Runtime / 年份组织）不逐篇列入主线——按具体版本号或发布日期直接进该目录检索；pywebview 的破坏性变更查阶段 11 的 migration 文档与「参考与追溯」的版本公告。
