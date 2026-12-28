# 官方案例解读 · Cookie 与下载

> 官方最小示例中的 Cookie 管理与文件下载。

## Cookie 与下载

`window.get_cookies()` 与 `window.clear_cookies()` 均无参数，分别返回全部 cookie 与清除全部 cookie（含 HttpOnly）；pywebview 不提供按 URL 过滤 cookie 的接口。`webview.clear_data(data)` 按 `WebsiteData` 枚举位（`COOKIES`/`CACHE`/`STORAGE`/`ALL`，可 `|` 组合）清除浏览级数据，比逐窗 `clear_cookies()` 更彻底。其约束为：须在 `webview.start()` 之后且有打开窗口时调用，否则抛 `WebViewException`；首屏未加载完成且在阻塞 handler 内调用会抛异常；Windows 上各窗口共享网站数据，清一次影响所有窗口；Qt 后端忽略 `WebsiteData.STORAGE`。「退出即清数据」应在 `closing` 事件里调用，而非 `start()` 前。

pywebview 没有 `events.download` 事件，启用下载只需在 `start()` 前设 `webview.settings['ALLOW_DOWNLOADS'] = True`，由引擎原生处理保存对话框；需自定义落盘路径时配合 `create_file_dialog(dialog_type=webview.FileDialog.SAVE, save_filename=...)`。
