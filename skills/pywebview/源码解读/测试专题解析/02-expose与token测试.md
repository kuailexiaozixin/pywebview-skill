# 02 · expose 与 token 测试：`test_expose.py` + `test_token.py`

> 解析 [`tests/test_expose.py`](../../pywebview/tests/test_expose.py)（60 行）与 [`tests/test_token.py`](../../pywebview/tests/test_token.py)（32 行）。分别锁定 [API专题解析/05](../API专题解析/05-expose与JS桥全链路.md) 中 `expose()` 的动态暴露合同与 [API专题解析/06](../API专题解析/06-safety三重令牌与来源校验.md) 中会话令牌的稳定性合同。

## 1. test_expose.py：四个暴露场景

| 测试 | 场景 | 断言 |
|---|---|---|
| `test_expose_single` | 建窗后、`start()` 前 `window.expose(get_int)` | `assert_js(window, 'get_int', 420)` |
| `test_expose_multiple` | 一次 expose 两个函数 | 420 与 420.420 都可调 |
| `test_expose_runtime` | **GUI 已跑起来后**（thread_func 内）动态 `expose` | 动态暴露即刻生效 |
| `test_override` | `js_api=Api()`（其 `get_int` 返回 421）**再** `expose(get_int)`（模块级函数返回 420） | 最终断言 420——后 expose **覆盖** js_api 同名方法 |

逐条读断言的理由：

- **`test_expose_runtime` 是关键差异化测试**：`expose_runtime` 在 `loaded` 之后、窗口存活期间调用 `window.expose(get_int, get_float)`，断言 JS 侧立即可调。锁定的实现机制是 `expose()` 内部对**已就绪窗口**重跑一次 `inject_pywebview`（生成新的 `bridge_token` 并重新注入）——「运行时动态加方法」不是文档口头承诺，是合同。
- **`test_override` 锁定优先级语义**：`js_api` 与 `expose` 的方法池是**同一个命名空间，后来者胜**。若后端把两者分字典存放、查找时 js_api 优先，此测试红。覆盖点也说明：js_api 的方法可以被运行时替换，安全敏感场景不要依赖「构造时传入即不可变」的直觉。

## 2. test_token.py：令牌的两个维度

### 2.1 `test_token`：令牌存在性（16-20）

```python
token = window.evaluate_js('window.pywebview.token')
assert token is not None
assert len(token) > 0
```

注意它读的是 **`window.pywebview.token`——会话令牌 `_TOKEN`**（Python 进程启动时生成一次，注入进 api.js 模板，见 [API专题解析/06](../API专题解析/06-safety三重令牌与来源校验.md)），不是 `pywebview._bridgeToken`（文档级、每次注入重置）。断言只到「非空」为止——**不锁格式、不锁长度**，避免实现从 UUID 换成其他随机源时误报。

### 2.2 `test_persistance`：导航后令牌稳定（22-32）

```python
token1 = window.evaluate_js('pywebview.token')
window.load_html('<div>new HTML</div>')
token2 = window.evaluate_js('pywebview.token')
assert token1 == token2
window.load_url('https://example.org')
token3 = window.evaluate_js('pywebview.token')
assert token1 == token2 == token3
```

`load_html` 与跨域 `load_url` 之后，`pywebview.token` **不变**。锁定的机制是会话令牌的「进程级一次生成」属性：api.js 每次注入时从模板拿到同一个 `%(token)s`。这与 `_bridgeToken` 形成鲜明对照——后者每次导航重置、且不在不可信页面提供（见 [03](03-js_api_origins来源校验测试.md) 中 `pywebview.token == ''` 的断言）。`load_url('https://example.org')` 能拿到 token，也印证 `example.org` 属于注入白名单里的公认可信导航目标。

排错锚点：若 `token1 == token2` 失败，说明某次改动把会话令牌从「模板注入」改成了「运行时生成」——api.js 的注入时序被破坏，需回查 `load_js_files` 与 `inject_pywebview`。

## 3. 两文件的空白区（读测试时须知）

`test_expose.py` **没有**测的：`expose` 传入受保护方法（`@_protected`/`_` 前缀）被拒的场景——那属于 `SecurityException` 行为，上游选择不在 GUI 循环里测（抛异常会打断 run_test 骨架），实际由 `test_util.py` 的纯函数级测试覆盖 `expose` 的枚举/过滤细节。`test_token.py` **没有**测 `bridge_token` 的轮换——`_jsApiCallback` 伪造防护在 `test_js_api_origins.py` 里用「旧 token 失效」间接锁定（见 [03 §4](03-js_api_origins来源校验测试.md)）。
