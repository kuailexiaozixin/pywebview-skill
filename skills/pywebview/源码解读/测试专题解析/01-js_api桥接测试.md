# 01 · js_api 桥接测试：`test_js_api.py`（225 行）

> 逐层解析 [`tests/test_js_api.py`](../../pywebview/tests/test_js_api.py)。被测链路是 [API专题解析/05-expose与JS桥全链路](../API专题解析/05-expose与JS桥全链路.md) 描述的 `expose → api.js 注入 → js_bridge_call` 全链——本篇从断言侧反向锁定每一段的行为合同。

## 1. 测试文件骨架

8 个测试，全部走 [`run_test`](00-测试体系总览.md#32-utilpy206-行测试工具四件套) 骨架：`create_window(js_api=...)` + `run_test(webview, window, 检查函数)`。被测 API 对象分四个类：

| 类 | 测试点 | 对应源码机制 |
|---|---|---|
| `Api` | 返回值类型全谱（int/float/string/dict/str-形似-JSON/引号转义）、异常传播、并发 | `js_bridge_call` 的返回值序列化与异常折叠 |
| `NestedApi` | 嵌套类属性（类引用 vs 实例）、同一实例两名字 | `inject_pywebview` 递归枚举 + `id()` 环检测 |
| `RecursiveApi` + `_Generative` | 无限深对象图不得 RecursionError | 深度上限 `JS_API_MAX_DEPTH=10` |
| `StrictApi` | CSP 禁 `unsafe-eval` 页面下桥是否仍可用 | `api.js` 是否依赖 `eval` |

## 2. `js_bridge`：返回值类型合同（189-200）

```python
assert_js(window, 'get_int', 420)
assert_js(window, 'get_float', 3.141)
assert_js(window, 'get_objectlike_string', '{"key1": "value", "key2": 420}')
assert_js(window, 'get_single_quote', "te'st")
assert_js(window, 'nested.get_int', 422)        # 嵌套类属性 → pywebview.api.nested.get_int
assert_js(window, 'nested_instance.get_int_instance', 423)
```

值得逐条读断言的理由：

- **`get_objectlike_string`**：Python 返回「长得像 JSON 的字符串」，JS 侧拿到的必须是**未二次解析的字符串**——锁定 `js_bridge_call` 不对 `str` 返回值做 `json.loads`/`JSON.parse` 双重处理。这是真实 bug 高发面：一旦有人「聪明地」把 str 结果再 parse 一遍，这条断言立刻红。
- **`get_single_quote` / `get_double_quote`**：锁定返回值走的是 `json.dumps`（或平台序列化）而非手拼字符串——手拼遇到引号必炸。
- **`nested.get_int`（422，类属性）与 `nested_instance.get_int_instance`（423，实例）**：证明 `inject_pywebview` 枚举 js_api 属性时**类引用与实例一视同仁**，且 `Api.nested = NestedApi`（未加括号）也在暴露面里。
- **`echo`/`multiple` 传参方向**：`assert_js(window, 'multiple', [1, 2, 3], 1, 2, 3)`——JS 收到的多返回值变数组（`multiple` 返回 tuple `(1,2,3)`），断言期望 `[1, 2, 3]`，锁定 **Python tuple → JS Array** 的映射。

## 3. `test_exception`：异常即 `'error'`（51-56 / 203-204）

```python
def exception(window):
    assert_js(window, 'raise_exception', 'error')
```

`assert_js` 的 `.catch` 分支把任何 JS 侧 Promise 拒绝折叠成字符串 `'error'`（见 [00 §3.2](00-测试体系总览.md)）。这条断言因此只验证一件事：**Python 异常能传导到 JS 侧 Promise 的 reject**，异常类型/消息不在此断言范围内（`ApiTestException` 是自定义异常类，纯为验证任意异常不被吞）。

## 4. `test_concurrent`：并发桥调（91-97 / 207-215）

5 个 `ThreadPoolExecutor` 线程同时调 `assert_js(window, 'echo', i, i)`。被测点：`js_bridge_call` 在多线程下的 **func 调度与 result_id 投递不串线**——每个线程的值必须各自回到各自线程（若结果按到达顺序广播，`i` 对不上号会立刻 fail）。注释「randomly fails on Windows」是重要元信息：上游承认 Windows 后端在此存在真实竞态，跑全套时单次失败不等于回归。

## 5. `test_skip_existing`：重复实例只暴露一次（100-105 / 218-219）

```python
assert window.evaluate_js('window.pywebview.api.nested_instance_duplicate === undefined')
```

`Api.nested_instance_duplicate = nested_instance`（**同一个实例的第二个名字**）。断言 JS 侧该名字是 `undefined`——锁定 `inject_pywebview` 的 `id()` 已见集合去重：**按对象身份去重，而非按属性名**。这是防止把同一 Python 对象序列化两遍（体积与一致性问题）的合同。

## 6. `test_recursive_attribute`：无限深对象图（108-116 / 141-147 / 222-225）

复现 issue #1838 的两个变体：

1. **`api.window = window`**：把 window 挂回 js_api 对象。历史上 `expose` 枚举会走进 `window.native`（平台原生控件对象），在原生对象内部无限递归直到 `RecursionError`。
2. **`_Generative.child`**（`@property` 每次返回全新实例）：`id()` 环检测**永远匹配不上**——每个新对象地址不同。此变体只能靠**深度上限**终止（`JS_API_MAX_DEPTH=10`），见 [API专题解析/05](../API专题解析/05-expose与JS桥全链路.md)。

最终断言 `assert_js(window, 'get_int', 420)`：深层问题链修好之后，**顶层正常方法仍然可调**——防止「修复 = 整个暴露面砍掉」这类假修复。

## 7. `test_js_api_without_unsafe_eval`：CSP 下的桥可用性（59-88）

页面 `<meta http-equiv="Content-Security-Policy" content="script-src 'unsafe-inline'">`——允许内联脚本、**禁 eval**。页面自己监听 `pywebviewready` 后调 `api.add(2,3)` 再回调 `api.report(sum)`。断言 `results == [5]`（10 秒 `reported.wait` 上限）。

含义：`api.js` 的 `_checkValue`/`stringify`/回调投递路径**不得依赖 `eval` 或 `new Function`**——注入用 `<script>` 标签（`add_js_script` 路径）不受 `unsafe-eval` 限制。这条测试是给「想用 eval 简化 api.js」的改动上的锁。

## 8. 资源层失败的两个测试（21-48）

这两个不跑 GUI 循环，直接 `pytest.raises(WebViewException)` 断言 `webview.start()` 启动期失败：

- **`test_js_resource_failure`**：把 `get_js_dir()` 指到 tmp_path 拷贝，塞进一个带**未解析占位符** `%(text_select)s` 的 `customize 2.js`。断言 `start()` 抛出含文件名的 `WebViewException`，且**窗口从未显示**（`events.shown.is_set()` 为 False）。锁定：`load_js_files` 的模板插值失败必须在任何窗口打开前上报——一个坏 JS 资源不能让所有页面的 JS API 悄悄失效。
- **`test_js_dir_missing`**：`get_js_dir` 抛 `FileNotFoundError` 时，`start()` 转 `WebViewException` 且 `__cause__` 保留原异常（`assert isinstance(caught.value.__cause__, FileNotFoundError)`）——锁定异常链不断裂。

## 9. 排错锚点

| 症状 | 定位 |
|---|---|
| `js_bridge` 全红 | 桥没注入：查 `pywebviewready` 是否触发、`_js_api_token` 是否写入 |
| 只有 `nested.*` 红 | `inject_pywebview` 递归/深度上限回归 |
| 只有 `test_concurrent` 偶红 | Windows 后端 `js_bridge_call` 结果投递竞态（上游已知） |
| `test_recursive_attribute` 红 | `JS_API_MAX_DEPTH` 或 `id()` 环检测被改动 |
| `test_js_api_without_unsafe_eval` 红 | api.js 引入了 eval/new Function |
