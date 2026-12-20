# 02 JS ↔ Python 桥接

> 基础用法（`js_api` 类、`expose`、`evaluate_js` 签名）以上游 [pywebview 官方跨域桥接](../pywebview/docs/guide/interdomain.md) 与 [API 参考](../pywebview/docs/api/README.md) 为准；本文件只记上游未覆盖的就绪时序、状态竞态与令牌禁令。这些纪律的底层依据（拒绝泛型代理、用 JSON 传消息、校验 origin、Remove exposed host objects）见 [WebView2 官方安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)。
> 本地实证时点：pywebview 6.2.1（探针全过；升级后以 `scripts/pywebview_capability_probe.py` 当场复跑为准）。

## 就绪时机：`pywebview.api` 必须等 `pywebviewready`

#### ⚠️ 桥接就绪时机：必须等待 `pywebviewready`

`pywebview.api` 在 `window.onload` 时**不保证已就绪**，页面加载后立即调用 `pywebview.api.xxx()` 会抛 `pywebview is not defined`。前端 JS 必须监听 `pywebviewready` 事件后再调用 Python：

```javascript
window.addEventListener('pywebviewready', function () {
  pywebview.api.get_data('Alice').then(result => { /* ... */ });
});
```

> 典型坑：页面首屏渲染 / HTMX 换页后立刻调 Python 拉初始数据，若未等 `pywebviewready` 会偶发失败。所有 `pywebview.api.*` 调用都应包在该事件回调内（或确保触发时机晚于该事件）。

## 共享状态竞态与变更订阅

#### 内置双向共享状态 `window.state`（pywebview 6.0+）

无需自建共享对象，pywebview 提供跨语言自动同步状态：

```python
window.state.counter = 0        # Python 侧赋值
# JS 侧读取：pywebview.state.counter（需经 pywebviewready 后可用）
```

> ⚠️ **写入时序（已实证）**：Python 侧对 `window.state` 的赋值与 JS 侧 `pywebviewready` 回调内的首次读取存在竞态。若 JS 在 `pywebviewready` 回调里**立即**读取 Python 尚未写入的属性，会得到 `undefined`。对策：① Python 在 `window.events.loaded` 中尽早写入；② JS 用 `setInterval` 轮询 / 重试读取（实测约 200ms 内即可读到 Python 已写的值）。

```javascript
pywebview.state.counter = 1;    // JS → Python 自动同步
console.log(pywebview.state.counter);
```

> 多窗口共享状态推荐用 `window.state` 替代"自建 SharedState 类 + js_api"的变通写法（见下方多窗口章节）。仅顶层属性变更会同步，嵌套对象变更不会自动传播。

**state 变更事件订阅（已实证 6.2.1）**：`window.state` 支持 `+=` / `-=` 订阅变更事件，回调签名为 `(event_type, key, value)`，`event_type` 为 `webview.state.StateEventType.CHANGE / DELETE`。Python 侧与 JS 侧引起的变更都会触发（回调在独立线程执行）：

```python
from webview.state import StateEventType

def on_state(event_type, key, value):
    if event_type == StateEventType.CHANGE:
        print(f'{key} -> {value}')

window.state += on_state     # 订阅
window.state -= on_state     # 退订
```

---

补充（6.2.1 实证）：`window.state` 支持 `+=` / `-=` 订阅变更，回调签名为 `(event_type, key, value)`，`event_type` 取 `webview.state.StateEventType.CHANGE` / `DELETE`；Python 与 JS 两侧引起的变更都会触发，回调在独立线程执行。探针 C5 实测：Python 写 `py_key`、JS 写 `js_key` 各产生一个 CHANGE 事件，值为服务端写入值。仅顶层属性变更会同步，嵌套对象变更不会自动传播。

## js_api 精细控制（6.0+，避免把不需要的对象暴露给 JS）

> 适用场景：js_api 对象的嵌套属性较多，只想暴露其中一部分，或要把 `Window` 句柄挂在 js_api 上而不刷错误日志。

1. **禁止某个嵌套类进入 JS**：给类 / 属性设 `_serializable = False`，序列化时会跳过（源码 `util.py:get_functions` 里 `if not getattr(attr, '_serializable', True): continue`）。本机 6.2.1 实测：js_api 对象上设 `_serializable=False` 的类不出现在 `pywebview.api`（实测 `api_keys` 不含它、JS 侧 `typeof` 为 undefined），普通嵌套类正常暴露。
2. **把 `Window` 挂在 js_api 上不再刷错误**：上游快照的 `get_functions` 已对 `name == 'native' and isinstance(obj, webview.Window)` 做跳过保护（装机版 6.2.1 是否含此保护请以探针当场探测为准——这是既往观察到的「快照与装机版行为漂移」）。另注：官方 changelog 提到暴露 Window 时省略 `dom`/`events`/`state`，但快照实际是通过 `@_protected` 装饰器保护 `run_js`/`evaluate_js`/`load_url`/`get_cookies`/`expose` 等方法——**以源码为准，别照抄 changelog 措辞**。

## js_api 桥设计两手法（源自 PPX 实践，可复用）

> 适用场景：js_api 方法较多、前后端接口要长期稳定、业务方法想写 `async def`。pywebview 本身不强制接口形态，这两条是把桥做窄做稳的通用手法，摘录自 [PPX 的 bridge.py](../examples/PPX/ppx_py/bridge.py)（本项目策展的干净框架包；机制剖析见 [PPX 深度解读](../examples/解读/07-ppx.md)）。

1. **稳定 RPC 命名 + 单一入口**：不要让 JS 直接调 Python 方法名（一改名前端就崩）。做法是给业务方法打标并注册到一张表：`@api_method('user.greet')` 写入 `__ppx_api_method__`，注册时 `inspect.getmembers` 只收集打了标的，JS 侧统一走一个 `call(method, params, request_id)` 入口（`Bridge.call`）；未命中或参数不符用结构化错误返回（`BridgeError(code, message)`），不给裸异常。收益：接口名与内部方法名解耦、暴露面收敛到"打过标的"、错误可预测。这比"把整个对象投影给 JS"安全得多，正是上文安全边界要的窄接口。
2. **同步桥适配 async 业务**：js_api 调用是同步的，业务却常是 `async def`。统一适配函数（PPX 的 `_resolve_awaitable`）：非 awaitable 直接返回；已能拿到 running loop 时 `asyncio.run`；否则开一个 daemon worker 线程跑 `asyncio.run(value)` 并 join 取结果——避免在已有事件循环的线程里直接 `asyncio.run` 抛错。配合"重活进后台线程、结果用 `run_js`/事件回投"的纪律，桥就不会阻塞 GUI 线程（见 SKILL.md 阶段 6 与本文「求值通道」节）。

## 安全边界：为什么桥接必须收紧

> **适用场景**：理解"为什么令牌禁令、来源校验、最小暴露面是硬纪律"。网页在浏览器里运行在沙箱中，进了桌面壳后桥接把 JS 和本地能力连起来——一处 Web 漏洞可能被升格成本机危害。来源：Microsoft WebView2 官方 `security` 文档、Electron 官方 Security、UIC 同行评审论文（PETS25，web→跨平台迁移的语义鸿沟）。

按信任链顺序设防，每环都假设前一环会失守：

1. **把所有 Web 内容当不可信**：桥接前先校验文档来源（`window.pywebview` 只证明是 WebView 内页面，不等于可信源）；导航、iframe、跳转都可能把页面换成别处。pywebview 6.x 已内建来源/令牌校验，`webview.token` 正是这套内部机制的一部分——**禁止业务读取或依赖它**，更不要自建绕过校验的通用代理。
2. **拒绝泛型代理，只暴露窄接口**：不要把一个大对象整体投影给 JS（WebView2 官方明确反对 generic proxy 和 large-scope host object）；按需暴露方法、校验参数。本技能对应做法见上文「js_api 精细控制」与下文令牌禁令。
3. **认清 XSS→RCE 的升级链**：在浏览器里 XSS 通常只是页面层问题；在带原生桥接的桌面壳里，若桥接设计不当，XSS 可借暴露的 API 读本地文件、执行命令（Electron 生态的 `nodeIntegration`/`contextIsolation`/`sandbox` 配置失当是重灾区）。pywebview 不暴露 Node，但**暴露给 JS 的每个 Python 方法都是潜在越权面**——只暴露必要的、无副作用的接口。
4. **跨平台语义鸿沟要实测**：web→桌面迁移不是零成本的——CSP 指令执行、敏感数据的传输加密、第三方对本地文件系统的访问，在不同 WebView 引擎里语义可能偏差（UIC PETS25 论文结论）。涉及安全的策略别只在开发浏览器上验证，要在目标平台 WebView 上实测。

> 一句话：桥接面越小、来源校验越严、越不依赖"浏览器默认安全"，套壳应用越接近原生应用的安全水位。

## 令牌禁令：`webview.token` 不是公开 API

⚠️ **`webview.token` 是内部密钥，禁止业务使用**：`webview.token` 是 pywebview 在 `util.guarded` 中用于校验 JS↔Python 桥接请求的随机令牌（模块级 `_TOKEN`，每次导入随机生成），**不是公开 API**，切勿在应用代码中读取或依赖它。

## `evaluate_js` 的一个硬限制

传入的代码被包进普通函数体执行，**不能用顶层 `await`**（实证抛 SyntaxError）。需要异步逻辑时用 `.then()` 链，或由 Python 侧发起 HTTP 请求后再回灌结果。

## 求值通道：版本相关坑 + 高频投递纪律

**先定性，不要照抄「必卡 60 秒」**（6.2.1 实测 + 快照源码）：

1. `util.js_bridge_call` 的注释明确写回调在**独立线程**执行，以免阻塞 UI 线程；`edgechromium.wait()` 在 UI 线程上会边等边 `Application.DoEvents()` 泵消息。
2. 本机 6.2.1 实测：js_api 回调线程内同步 `evaluate_js('1+1')` 约 1 ms、`run_js('void 0')` 约 2 ms，**未复现互等**。
3. 「60fps 循环里调 `run_js` 偶发卡 60 秒」的土壤是 4/5.x（回调在 UI 线程同步执行）。依赖声明写 `pywebview>=4.0` 的项目尤其要先确认实际版本。
4. 判定动作：先跑 `scripts/pywebview_capability_probe.py` 的「回调内求值计时」项；超阈值（默认 500 ms）才按互等问题处理，正常则不绕开标准 API。

**区分两种「高频」问题，别混为一谈**（issue #1545 + 官方 6.0 changelog）：

1. **js_api 高频调用使 JS 掉帧**——旧版 `_checkValue` 用 1ms `setInterval` 轮询返回值是瓶颈；**6.0 起改为 callback 机制已修复**（changelog: "Modify JS API to use callback instead of setInterval #1607"）。6.x 无需再为掉帧绕开标准 `pywebview.api.*`。本机 6.2.1 实测：60 次连续 api 调用总耗时约 38 ms，无掉帧。
2. **回调内同步求值卡住**——由上一条「求值通道」的线程模型决定，与 setInterval 无关；6.2.1 毫秒级，4/5.x 才有互等风险。

> 仅当项目锁定 5.x 时，才对高频 api 调用考虑降频 / 合并；6.x 直接正常使用即可。

**仍然成立的工程纪律**（高频更新、配置写盘按序做）：

1. 后台循环与高频更新**只投递不等待**：`window.run_js(...)` / `evaluate_js` 交给专用队列，回调里不嵌套同步求值、不做阻塞 IO。
2. **同 key 合并 + 过期帧丢弃**：保留最新值，用自增 token 标记帧序；旧帧到达直接丢，不排队积压。
3. 配置保存走**单次原子往返**：一次调用提交整个 patch；导入按字段合并，不整体覆盖用户已有配置。
4. **别把 `Window` / 原生对象挂在 js_api 实例属性上**。6.2.1 装机版的 `get_functions` 会递归遍历原生对象树，刷出大量 COM/线程错误日志；技能随附的上游快照已加 native 跳过保护——这是 **快照与装机版的行为漂移**，以 `scripts/pywebview_capability_probe.py` 当场探测为准，不要凭源码快照断言线上行为。
