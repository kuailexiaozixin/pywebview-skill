# 源码解读 · 测试专题解析

> 上游 `pywebview/tests/`（约 7500 行）按专题逐层解析，共 20 篇（00–19）：[00](00-测试体系总览.md) 先建立三层测试体系全局图（桌面 pytest 单元 / smoke 实机 / Android 真机）并给出按 API 面的「断言口径速查表」（§4.1，取代原顶层 `03-测试套件断言` 的总表），01–16 按被测 API 面逐文件深解桌面 pytest 层，17 讲 smoke_test 实机套件，18 讲 Android 真机层，19 讲外部窗口质检出口与截图首帧等待。被测源码的模块定位见 [01-模块地图与行为路由](../01-模块地图与行为路由.md)。

- **[00](00-测试体系总览.md)** — 三层测试体系、平台矩阵、公共基础设施（`conftest.py` 的 `reload_webview` autouse fixture、`set_env`、`quiet_console_log`；`set_gui` 为文件尾部注释掉的预留后端开关、`run_qt.py` 以 `PYWEBVIEW_GUI` 环境变量驱动）、`tests/util.py:run_test` 工具四件套与驱动脚本（`run.py`/`run_qt.py`/`run.ps1`/`run.sh`）。
- **[01](01-js_api桥接测试.md)** — `test_js_api.py`：`expose → api.js 注入 → js_bridge_call` 全链（[API专题解析 05](../API专题解析/05-expose与JS桥全链路.md)、[12](../API专题解析/12-js注入层与模板插值.md)）的断言侧行为合同。
- **[02](02-expose与token测试.md)** — `test_expose.py` + `test_token.py`：`expose()` 动态暴露合同与会话 `_TOKEN` 稳定性合同。
- **[03](03-js_api_origins来源校验测试.md)** — `test_js_api_origins.py`：来源白名单与 `js_api_guard` 的行为级验收（逐条攻击面回归）。
- **[04](04-serialization序列化测试.md)** — `test_serialization.py`：`evaluate_js` 返回值 JS→Python 反序列化（`stringify` + `parse` 路径）。
- **[05](05-evaluate_js与run_js测试.md)** — `test_evaluate_js.py` + `test_run_js.py`：同步/异步两条求值通道的断言与包装脚本魔法标记。
- **[06](06-state共享状态测试.md)** — `test_state.py`：`State` 双向同步矩阵（Python↔JS × 写/删/事件 × 属性式/字典式）。
- **[07](07-dom操作测试.md)** — `test_dom.py`：DOM 查询/遍历/属性/事件/`classList`/`PropsDict`/Drop 全链（45 个子测试）。
- **[08](08-窗口几何与形态测试.md)** — `test_window` / `test_resize` / `test_move_window` / `test_screens` / `test_min_size` / `test_noresize` / `test_on_top` / `test_hide_window` / `test_set_title` / `test_get_current_url` / `test_simple_browser`：窗口几何与标题行为。
- **[09](09-视觉形态与透明测试.md)** — `test_transparent` / `test_bg_color` / `test_vibrancy` / `test_frameless` / `test_fullscreen` / `test_toggle_fullscreen` / `test_user_agent`：透明、边框与全屏形态。
- **[10](10-事件生命周期与死锁测试.md)** — `test_events.py` / `test_deadlocks.py` / `test_async.py`：事件生命周期与 blocking handler 内求值死锁防范。
- **[11](11-start与单实例测试.md)** — `test_start.py` + `test_single_instance.py`：`start()` 行为与单实例锁。
- **[12](12-http_server与请求响应测试.md)** — `test_http_server.py` / `test_request.py` / `test_response.py` / `test_cookies.py` / `test_download.py`：内置 HTTP 服务与 Cookie/下载。
- **[13](13-多窗口与js_api跨窗口测试.md)** — `test_multi_window.py`：多窗口创建、独立 js_api 注入与跨窗口调用。
- **[14](14-clr运行时与webview2core差异测试.md)** — `test_clr_runtime.py`：coreclr/netfx 运行时选择、`lib/` 双布局与 `pywebview-runtimeconfig.json` 字段断言。
- **[15](15-load_html-localization-get_elements-url_load-get_current_url-simple_browser.md)** — `test_load_html.py` / `test_localization.py` / `test_url_load.py` / `test_get_current_url.py` / `test_simple_browser.py`：内容加载与本地化一组杂项用例。
- **[16](16-test_util.py_辅助函数测试专题.md)** — `test_util.py`（约 1350 行）：`util.py` 辅助函数（桥接分发、令牌校验、JS 注入、后端选择等）逐类拆解。
- **[17](17-smoke_test实机测试专题.md)** — `tests/smoke_test/main.py` + `tests/*.js`：Mocha/Chai 实机冒烟套件与 `TestAPI` 汇总接口。
- **[18](18-android真机测试专题.md)** — `tests/android/`（`main.py` + `ci_check.sh` + `shared/` 软链）：Android 真机 pytest 套件与 `PYWEBVIEW_TEST_RESULT` 汇总。
- **[19](19-外部质检与截图首帧.md)** — 外部窗口质检出口（pywebview-mcp 零改源码注入 + CDP / Playwright 附着）与截图首帧等待（`events.loaded` 门控、`CapturePreviewAsync` UI 线程约束、无头降级 DOM 法），承接原顶层 `03` 的两节内容。

所有文档均使用相对链接（相对于本技能根目录），`../../pywebview/...` 即为对应测试源码入口。若要在本地预览，请在技能根目录下运行 `python check_self_authored_contract.py` 契约检查。
