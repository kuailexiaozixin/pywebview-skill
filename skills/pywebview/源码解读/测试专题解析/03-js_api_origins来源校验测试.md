# 03 · 来源校验测试：`test_js_api_origins.py`（243 行）

> 解析 [`tests/test_js_api_origins.py`](../../pywebview/tests/test_js_api_origins.py)——[API专题解析/06-safety三重令牌与来源校验](../API专题解析/06-safety三重令牌与来源校验.md) 所述安全模型的**行为级验收**。这里每个测试都是一条攻击面的回归测试。

## 1. 测试基建：自建第二源（37-51）

```python
@pytest.fixture(scope='module')
def other_origin(tmp_path_factory):
    ...
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler)   # 端口 0 = 随机
    ...
    yield f'http://127.0.0.1:{server.server_address[1]}'
```

用 `ThreadingHTTPServer` 起一个**独立 origin**（随机端口保证与被测窗口的内置服务器不同源），下挂四类页面：

| 页面 | 模拟的攻击/场景 |
|---|---|
| `SPOOF_PAGE` | 预置 `window.pywebview = {state:{}, _returnValuesCallbacks:{}}`——**页面伪造 pywebview 命名空间**，等注入代码往里写东西 |
| `PLAIN_PAGE` | 普通第三方页面 |
| `FRAME_PAGE` | 含 iframe 的页面——**同源 iframe 是否能拿到桥** |
| `CAPTURE_PAGE` | 重写 `window.eval = function(code) { window.captured = code }`——**捕获注入器试图执行的脚本内容**，验证结果投递不落到不可信页面 |

两个等待助手：`wait_for_title`（轮询 `document.title` 判导航完成）与 `wait_for_api`（轮询 `typeof pywebview.api.echo == 'function'` 判注入完成）——都是 `run_js`（不解析返回值）轮询，10 秒上限。

## 2. `test_navigated_origin_gets_dom_but_no_api`：核心切面（73-113）

窗口先加载 `html='<html>start</html>'`（本地源，有完整桥），然后 `location.href` 跳到伪造页。逐段断言：

1. **跳转前**：`typeof pywebview.api.echo == 'function'`——基线成立。
2. **跳转后**（等 title='spoof' + 1 秒让 load handler 跑完）：
   - `typeof pywebview.api.echo == 'undefined'`——**不可信源不注入 JS API**；
   - `pywebview.token == ''`——**会话令牌不落给不可信页面**（注意是空串而非 undefined：注入器写入了壳，但把敏感值置空）；
   - **State 双向隔离**：Python 侧 `window.state.secret = 'value'` 到不了该页面（`pywebview.state.secret === undefined`）；反过来页面伪造 `pywebview._jsApiCallback('pywebviewStateUpdate', ...)` 也进不了 Python（`'forged' not in window.state`）；
3. **但 DOM API 仍在**：`window.dom.get_element('body')` 可用、`body.events.click` 事件可订阅、点击能触发回调——锁定架构决定：**DOM 操作与桥的安全级别不同**，导航后 DOM 门面重建、桥不重建。
4. **UI 脚本仍在**：默认 `text_select=False` 注入的 `user-select` 样式存在——注入器对不可信页面仍应用 UI 定制（customize.js），只是不给 api/token。

这一条测试同时锁定了「什么给、什么不给」的完整边界——改动 `is_js_api_allowed`/`_is_trusted_document` 任何一处都会在此爆红。

## 3. `test_listed_origin_gets_api` 与生效时机（116-154）

- **`test_listed_origin_gets_api`**：`webview.settings['ALLOWED_ORIGINS'] = [other_origin]` 后导航过去，`wait_for_api` 通过——**白名单生效路径**。注意：此测试**没有恢复全局 settings**，靠 `conftest` 的 `reload_webview` 把模块状态重置（`settings` 是模块级 dict，reload 即回到默认）。
- **`test_allowed_origins_apply_from_the_next_page_load`**：白名单修改的**生效时机**。流程：先导航到 plain（无桥）→ 运行时把 origin 加进白名单 → 立刻伪造调用 `_jsApiCallback('exposed', [1], 'call')`，断言 `calls == []`（**当前已加载页面不会补发**）→ `location.reload()` 后 `wait_for_api`，同样的伪造调用这次 `calls == [2]`。锁定：**白名单在注入时刻评估，改配置不追溯已加载页面**。

## 4. 信任通道的两个测试（157-193）

- **`test_origin_loaded_from_python_gets_api`**：Python 侧 `window.load_url(f'{other_origin}/plain.html')` 导航过去**有** api——`load_url` 表示开发者显式信任该目标，属于注入白名单逻辑认可的入口（与 JS 侧 `location.href` 跳转形成对照组）。
- **`test_blank_loaded_from_python_gets_api`**：`load_url('about:blank')` 也有 api——`about:blank` 继承发起页面的信任级别，不能一刀切禁。
- **`test_guard_is_false_in_a_frame_of_an_allowed_origin`**：加载 frame.html（该 origin 已在白名单），取 `util.js_api_guard(window)` 生成的守卫表达式：主窗口求值为 `True`；iframe 的 `contentWindow.eval(guard)` 求值为 `False`。锁定 `_is_trusted_document` 判定含 **`window === window.top`**（顶层窗口检查）——同源 iframe 不给桥，防止攻击者把受信页面嵌进恶意页面框架。

## 5. `test_result_after_navigation_does_not_reach_page_eval`：迟到的结果不得落进新页面（196-225）

最精细的攻击面测试。`DelayedApi.delayed()` 阻塞在 `release` 事件上；流程：

1. `pywebview.api.delayed()` 发起调用（调用进行中）；
2. **调用挂起期间**导航到 CAPTURE_PAGE（重写了 `window.eval`）；
3. 放行 Python，让结果开始回传；
4. 断言 `window.captured === undefined`——**迟到的结果投递代码不会在新页面里执行**。

锁定的机制：结果回调带导航代际校验（`js_bridge_call` 投递前检查窗口当前文档是否还是发起调用时的那份）——「敏感 API 结果跨导航泄漏」是真实攻击面（敏感值可被下一页面捕获）。`finally` 里 `api.release.set()` 保证失败路径不悬挂整个测试进程。

## 6. 平台特例：`test_failed_provisional_navigation_preserves_bridge`（228-243）

```python
@pytest.mark.skipif(sys.platform != 'darwin' or ..., reason='WKWebView provisional navigation behavior')
```

仅 macOS Cocoa。导航到 `http://127.0.0.1:1/`（必然连接失败）：断言 `_bridgeToken` 不变、`api.echo` 仍存在且调用成功。锁定 WKWebView **provisional navigation 失败不重置桥**——Cocoa 特有的「导航开始即触发 document 变更」路径，失败导航不算一次真实文档切换。

## 7. 排错锚点

| 症状 | 定位 |
|---|---|
| `test_navigated_origin...` 中 token 断言红 | api.js 模板把会话令牌无条件注入了不可信页面 |
| State 双向隔离红 | `js_bridge_call` 的 `pywebviewStateUpdate/Delete` 分支漏了信任检查 |
| `test_guard_is_false...` 红 | `_is_trusted_document` 丢了 `window.top` 判定 |
| `test_result_after_navigation...` 红 | 结果投递缺导航代际校验（高危回归） |
| `test_allowed_origins_apply...` 红 | 白名单改动被做成了「热更新当前页面」——违反注入时刻评估语义 |
