# 02 JS ↔ Python 桥接

> 基础用法（`js_api` 类、`expose`、`evaluate_js` 签名）以上游 `pywebview/docs/guide/interdomain.md` 与 `api/README.md` 为准；本文件只记上游未覆盖的就绪时序、状态竞态与令牌禁令。
> 本地实证时点：pywebview 6.2.1（探针 C1–C5 十六项全过，2026-12-13 复跑）。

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

## 令牌禁令：`webview.token` 不是公开 API

⚠️ **`webview.token` 是内部密钥，禁止业务使用**：`webview.token` 是 pywebview 在 `util.guarded` 中用于校验 JS↔Python 桥接请求的随机令牌（模块级 `_TOKEN`，每次导入随机生成），**不是公开 API**，切勿在应用代码中读取或依赖它。

## `evaluate_js` 的一个硬限制

传入的代码被包进普通函数体执行，**不能用顶层 `await`**（实证抛 SyntaxError）。需要异步逻辑时用 `.then()` 链，或由 Python 侧发起 HTTP 请求后再回灌结果。
