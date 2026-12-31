# 源码解读 · 扩展专题解析

> pywebview 未封装浏览器扩展 API，本专题按「底层 API 与后端接入点 → 用户脚本替代路线 → 安全边界」的顺序，说明原生扩展能力在 pywebview 中能走通到哪一步、哪条路线已实测、哪条只是源码与签名实证。源码依据为 [`pywebview/webview/`](../../pywebview/webview/) 与随附官方 docs。

从 [WebView2 扩展 API 与后端接入点](01-WebView2扩展API与后端接入点.md) 入手，核对随包 Core.dll 的环境开关与 Profile 方法签名、两个 Windows 后端的 options 构造差异与 pythonnet 运行时选择，并给出真实窗口已验证的扩展环境开关与未打包扩展加载链路；再看 [用户脚本替代路线](02-用户脚本替代路线.md)，掌握已真实窗口验证的 `AddScriptToExecuteOnDocumentCreatedAsync` 注入与线程、首屏、DOMContentLoaded 三条约束；最后在 [扩展与安全边界](03-扩展与安全边界.md) 中把扩展内容脚本与用户脚本放进按文档授权、CSP 与 `token` 的安全模型里收敛选型。官方能力面见 [WebView2 官方功能与 API 全景](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md)，官方安全条款见 [pywebview 官方安全文档](../../pywebview/docs/guide/security.md)，本专题只记源码对接与实测边界。
