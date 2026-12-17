# pywebview-mcp 深度解读（外部验证工具）

> 这是 8 个示例中**唯一"非应用"条目**——它不是 pywebview 应用，而是一个 FastMCP 服务器，让 AI agent 观察/驱动/调试一个**正在运行**的 pywebview 桌面窗口，且**零改 app 源码**。它补齐了 examples/ 缺失的"运行时 UI 端到端验证"面，与 [SKILL.md](../../SKILL.md) 阶段 9 的 pytest/smoke_test（守逻辑回归）互补——它守"真实窗口"。
> 项目本体：[../pywebview-mcp/](../pywebview-mcp/)　|　项目 README：[../pywebview-mcp/README.md](../pywebview-mcp/README.md)
> 上游：[`com55/pywebview-mcp`](https://github.com/com55/pywebview-mcp) @ `0da11a2`（上游完整快照）

## 一、它解决什么问题

pywebview 应用的端到端验证有个空白：pytest 能测 js_api 逻辑，但测不了"窗口真的渲染了吗、按钮点了页面变了吗、布局有没有溢出"。Selenium/Playwright 面向浏览器，管不了桌面壳里的 WebView。pywebview-mcp 的解法是：在 app 进程里注入一个轻量 HTTP 桥，MCP server 通过它读 DOM/调 API/截图，AI 用自然语言驱动。核心约束是**零改 app 源码**——靠 `launch_app` 自动 monkey-patch `webview.start` 完成注入。

## 二、架构分层

```
AI agent
  ↓ MCP 工具调用
pywebview_mcp/server.py（FastMCP server，独立进程）
  ├─ 工具：screenshot / get_dom_tree / find_element / click / call_api / eval_python / ...
  ├─ 交互通道 → httpx → app 内 HTTP 桥（port 7891）→ evaluate_js / js_api
  └─ 截图通道 → CDP（port 9222）→ Page.captureScreenshot
目标 app 进程（被驱动，源码零改）
  └─ launch.py 注入：隔离 PYTHONPATH 副本 → bridge.py + dom_scripts.py + cdp_env.py
      └─ bridge.install_bridge(window)：注册 HTTP 路由 + 捕获日志 + hook webview
```

## 三、核心机制链一：零改源码的注入（launch.py）

这是本例最精巧的部分。`launch_app()` 要让目标 app 在不改一行源码的前提下加载桥：

1. **隔离 PYTHONPATH 副本**（`inject_root_for`/`bridge_package_root`）：把 `pywebview_mcp` 包里**只需要的文件**（白名单：`bridge.py`/`dom_scripts.py`/`cdp_env.py`）拷到一个隔离目录，把这个目录放到 app 子进程的 `PYTHONPATH`。注释明确："Never copy server/CDP deps into the app"——避免把 server 侧的 fastmcp/httpx/websocket-client 漏进 app 环境造成 cffi 版本冲突。**只给 app 它真正需要的桥模块**。
2. **不继承 server 的 PYTHONPATH**（`launch_env_overrides`）：`overrides["PYTHONPATH"] = root` 直接覆盖，注释"Do not inherit the MCP server's PYTHONPATH — it leaks uvx site-packages into the app"。
3. **argv 构建**（`launch_argv`）：默认 `uv run python -m pywebview_mcp <script>`（快路径），或 `python <script>`；app 通过 `-m pywebview_mcp` 启动时，桥会自动 hook。
4. **agent 友好报错**（`launch_error` + `HINTS`）：给出可操作提示——如"日志长时间为空可能卡在 webview.start 前的原生对话框""冷启动把 timeout 调到 60-90"。`validate_project_root`/`resolve_entry_script` 先校验输入。

**链条结论**：`白名单拷桥模块 → 隔离 PYTHONPATH 覆盖 → uv run 起 app → 桥自动注入`。这是"在不改目标代码的前提下插桩"的通用范式。

## 四、核心机制链二：两条能力通道（HTTP 桥 vs CDP）

本例把能力拆成两条独立通道，各有明确边界：

**通道 A：交互走 pywebview 自身的 `evaluate_js`**（`bridge.py`，渲染器无关）
- `_eval_js(script, timeout=5)`：在 app 的窗口线程上调 `window.evaluate_js`，带超时；超时给出"主线程可能被原生对话框（文件选择器/消息框）阻塞"的诊断提示——这是对 pywebview 死锁特性的精准处理。
- `get_dom_tree`/`find_element`/`click`/`type_text`/`press_key`/`scroll` 全走 `dom_scripts.py` 里注入页的 JS（如 `DOM_TREE`/`FIND_ELEMENTS`/`CLICK_ELEMENT` 模板，`% json.dumps(...)` 填参）。**不依赖 CDP**，所以 macOS Cocoa / Linux GTK 也能用。
- `call_api(method, args, kwargs)`（`_call_api`）：直接 `getattr(_js_api, method)` 调 js_api 方法，跳过 DOM，最快。
- `eval_python`（`_py_eval`）：在 app 进程里 `eval`/`exec` 代码，上下文注入 `window`/`webview`/`api`——强大的调试口，也是最大的风险面（见批判）。

**通道 B：截图走底层渲染器的 CDP**（`cdp.py` + `cdp_env.py`）
- `capture_screenshot`：`httpx.get("http://127.0.0.1:{cdp_port}/json")` 找 page target → websocket 连上 → 发 `Page.captureScreenshot`。
- **CDP 不是 pywebview 自有协议**，是底层渲染器（WebView2/Qt Chromium）的原生 CDP；pywebview 只通过 `REMOTE_DEBUGGING_PORT` 设置把 `--remote-debugging-port` 透传给渲染器。
- **仅 edgechromium/qt 有 CDP 口**，macOS Cocoa / Linux GTK 无截图能力。
- `cdp_env.ensure_webview2_cdp_flags()`：设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 追加 `--remote-allow-origins=*`——**WebView2 默认拒绝 CDP WebSocket 客户端（403）**，必须在环境创建前设这个 flag。这是截图能工作的关键前提。

**通道选择判据**：要"看"（截图）走 CDP 且仅 Win/WebView2/Qt；要"操作/读 DOM/调 API"走 evaluate_js，全平台。README 也点明"Prefer call_api() when js_api exists"——有 js_api 时优先调它而非模拟点击。

## 五、核心机制链三：状态/日志与生命周期

- **就绪判定**（`_ready_from`）：综合 `dom_ready`/`has_content`/`pywebview_ready`/`idle_ms`/`quiet_ms` 多维判断 app 是否真的就绪，而非单一信号——比"等 load 事件"稳健。
- **健康探针**（`_health`）：**刻意不调 evaluate_js**，只返回 `{ok, bridge, has_window}`——因为 UI 线程忙时 evaluate_js 会卡，健康探针必须即时。这是"探活在忙时不阻塞"的正确设计。
- **日志捕获**（`_LogCapture`）：`logging.Handler` 把 app 日志收进 `_log_records`（上限 500，`pop(0)` 淘汰），供 `get_logs` 读取。
- **进程树清理**（`_kill_proc_tree` / `_request_app_quit`）：stop 时先请求 app 优雅退出（`_quit` → `window.destroy()`），超时再杀进程树——避免残留。
- **重试**（`_request_with_retry` / `_should_retry` / `_bridge_gone`）：桥暂时不可达时重试，区分"临时抖动"与"桥真的没了"。

## 六、设计思想与原则

1. **零侵入**：靠 PYTHONPATH 注入 + monkey-patch，不改目标 app 源码——这是它作为"通用工具"能成立的前提。
2. **能力分通道**：交互（evaluate_js，全平台）与截图（CDP，Win/Qt）分离，各自有清晰的适用边界和降级说明。
3. **隔离依赖**：只把桥必需模块拷进 app 环境，严防 server 依赖泄漏（cffi 冲突）。
4. **忙时探活**：健康探针不碰 evaluate_js，UI 线程卡住时仍能应答。
5. **诊断友好**：超时/失败都给可操作提示（原生对话框、冷启动 timeout、CDP flag），不是裸报错。

## 七、pywebview API 精解

| 机制 | 本例用法 | 要点 |
|---|---|---|
| `window.evaluate_js` | DOM 查询/点击/调 API 的底层通道 | 带超时，主线程忙时会卡 |
| `REMOTE_DEBUGGING_PORT` | 透传给渲染器开 CDP | pywebview 设置，非自有协议 |
| `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` | 加 `--remote-allow-origins=*` | WebView2 CDP 必需，环境创建前设 |
| `window.destroy()` | 请求 app 优雅退出 | stop 时先礼后兵 |
| `js_api`（app 侧） | call_api 直调 | 有 js_api 时优先于 DOM 模拟 |

> 注意：这一例的价值不在"用 pywebview API"，而在"从外部驱动/观测 pywebview 窗口"——它依赖的是 pywebview 的 evaluate_js 和渲染器 CDP 两个口子。

## 八、可借鉴实践

- 给任意 app 做无侵入插桩：白名单拷最小模块 + 隔离 PYTHONPATH 覆盖，别把工具链依赖漏进目标环境。
- 健康探针绝不能调用会阻塞的 API（evaluate_js），用独立轻量信号。
- 多能力按通道拆，每条通道标注平台边界和降级行为，别混在一个接口里。
- 超时/失败信息要"可操作"——告诉用户下一步做什么，而非仅抛异常。

## 源码级机制链：外部进程如何零改源码驱动运行中窗口

沿 `server.py` + `bridge.py` 的真实行号串起"MCP 工具调用 → HTTP 到应用内 bridge → evaluate_js 操作 DOM"：

1. **应用内 bridge 注入**（`bridge.py:24, 61-84`）：`_window` 全局保存注册窗口（第 24 行）；`_eval_js(script, timeout=5.0)`（第 61 行）是核心——`_window.evaluate_js(script)`（第 67 行）真正执行 JS，并带超时保护（第 84 行"main thread may be blocked"诊断）。应用只需 `install_bridge(window)` 即在 `webview.start` 前挂上这个 HTTP 服务。

2. **就绪判定**（`bridge.py:34-36`）：`_ready_from(dom_ready, has_content, pywebview_ready, idle_ms, quiet_ms)` 是纯函数——DOM complete + 有内容 + pywebview API 就绪 + UI 静止，四个条件全满足才算可驱动。纯函数设计让它可脱离 pywebview 单测。

3. **MCP 工具层**（`server.py:249-378`）：`screenshot()`（第 250 行）、`get_dom_tree()`（第 265 行）、`click()`（第 324 行）、`type_text()`（第 358 行）等 `@mcp.tool()` 装饰器暴露给 AI agent；每个工具转调应用内 bridge 的 HTTP 端点（`_get`/`_post`，第 165/177 行）。

4. **截图走 CDP**（`server.py:24-25, 250-257`）：`capture_screenshot` 来自 `cdp.py`，经 `ensure_webview2_cdp_flags`（第 25 行）启用 CDP——绕开合成层截图的空洞问题（呼应 [04 原生交互](../../references/04-native-interaction.md) 的截图坑）。

**链条结论**：`AI agent → MCP tool → HTTP 请求 → 应用内 bridge._eval_js → window.evaluate_js → DOM 操作/截图`。零改源码的关键：bridge 是可选注入的旁路，应用本身不知情——这是"外部客户端集成"路线的范本。


## 九、局限与批判

- **eval_python 是巨大风险面**：在 app 进程 eval 任意代码，仅适合本地调试，绝不能暴露到不受信网络。
- **截图平台受限**：CDP 截图仅 edgechromium/qt，macOS/Linux 用户拿不到截图——README 已诚实标注，但功能不完整。
- **依赖 WebView2 CDP flag**：`--remote-allow-origins=*` 放宽了 CDP 的访问来源，有安全权衡；且必须在环境创建前设，时机错了截图全失败。
- **外部工具、不随技能分发**：本例是"按需拉起"的工具（`uvx --from git+...`），不在技能运行时路径上——它的 SKILL 在 `skills/pywebview-mcp/SKILL.md` 单独分发。
- **注入机制版本敏感**：monkey-patch `webview.start` 依赖 pywebview 内部实现，pywebview 升级可能破坏——上游锁定 `pywebview>=6.0`。

## 十、关键文件索引

| 文件 | 职责 |
|---|---|
| `pywebview_mcp/server.py` | FastMCP 工具定义 + 生命周期 + 重试 + 进程清理 |
| `pywebview_mcp/bridge.py` | 注入 app 的 HTTP 桥：evaluate_js/log 捕获/call_api/eval_python |
| `pywebview_mcp/launch.py` | 隔离 PYTHONPATH 注入 + argv + agent 友好报错 |
| `pywebview_mcp/cdp.py` + `cdp_env.py` | CDP 截图 + WebView2 CDP flag |
| `pywebview_mcp/dom_scripts.py` | 注入页的 JS 模板（DOM 树/找元素/点击） |
| `examples/test_app.py` | 被驱动的示例 app |
| `skills/pywebview-mcp/SKILL.md` | 上游自带的用法 SKILL |
| `tests/` | 桥/CDP/launch 单测 |
