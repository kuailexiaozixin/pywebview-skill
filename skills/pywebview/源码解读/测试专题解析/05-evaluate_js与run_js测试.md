# 05 · 双通道求值测试：`test_evaluate_js.py`（250 行）+ `test_run_js.py`（67 行）

> 解析 [`tests/test_evaluate_js.py`](../../pywebview/tests/test_evaluate_js.py) 与 [`tests/test_run_js.py`](../../pywebview/tests/test_run_js.py)。两条求值通道的源码级合同见 [API专题解析/04-evaluate_js与run_js双通道](../API专题解析/04-evaluate_js与run_js双通道.md)；本篇从断言侧逐条锁定 `evaluate_js` 包装脚本里的每一个魔法标记。

## 1. evaluate_js：值类型面（74-207）

十个类型测试（mixed/array/object/string/int/float/undefined/null/nan/body/document/node）全部是「页面内声明函数、尾表达式取值、Python 侧断言往返」。类型映射合同：

| JS 返回 | Python 收到 | 测试 |
|---|---|---|
| `[undefined, 1, 'two', 3.00001, {four: true}]` | `[None, 1, 'two', 3.00001, {'four': True}]` | `array_test` |
| `{1: 2, 'test': true, obj: {...}}` | `{'1': 2, 'test': True, 'obj': {'2': False, '3': 3.1}}` | `object_test` |
| `undefined` / `null` / `NaN` | **全部 `None`** | `undefined/null/nan_test` |
| `document.body` / `document` / `querySelector('#node')` | dict：`nodeName`/`id`/`innerText` 等自有属性展开 | `body/document/node_test` |

注意 `object_test` 的键变化：JS 数字键 `1`、`2`、`3` 到 Python 全变字符串键——序列化经 JSON 文本中转的必然结果（JSON 对象键必为字符串），这条断言把「经 stringify 中转」的实现路径也一并锁死了。

## 2. `mixed_test`：三个魔法标记的行为（74-93）

```python
result = window.evaluate_js("...多行脚本，含注释、函数定义、尾调用 test();")
assert result == 4
assert window._callbacks == {}
```

- **多行脚本 + 注释 + 函数声明**能工作——锁定 `escape_string(script)` 对换行/引号的转义（包装是 `eval("{escaped}")`，转义失败会语法错误）。
- **`window._callbacks == {}`**——无 callback 的调用**不得在回调注册表留垃圾**（[window.py:196](../../pywebview/webview/window.py) 定义 `self._callbacks`，只有传 callback 才写入）。

```python
assert window.evaluate_js('2 + 2', lambda result: None) == 4
assert window._callbacks == {}
```

- 传了 callback 但**表达式不是 Promise**：同步结果直接返回（4），且回调注册项**立刻清掉**——对应 [window.py:545-552](../../pywebview/webview/window.py)：非 Promise 时 `result is not None` 则 `self._callbacks.pop(unique_id, None)`。注释里点出 Qt 的坑：Qt 无结果处理器时回退 `None`，无法区分「没返回」与「返回 None」，此时保留回调。

```python
assert window.evaluate_js('({pywebviewPromise420: true})') == {'pywebviewPromise420': True}
```

- **只有传 callback 才启用 Promise 分支**：没传 callback 时脚本里没有 `handle_promise` 段，一个恰好叫 `pywebviewPromise420` 的普通对象必须**原样返回**，不被误判为 Promise 标记。这条断言封死「无条件启用 Promise 探测」的改动。

## 3. `exception_test`：JS 异常 → Python 异常（217-223）

```python
with pytest.raises(webview.errors.JavascriptException):
    window.evaluate_js('eklmn')          # ReferenceError
with pytest.raises(webview.errors.JavascriptException):
    window.evaluate_js('eklmn', lambda result: None)
assert window._callbacks == {}
```

锁定包装脚本的 catch 分支（[window.py:526-533](../../pywebview/webview/window.py)）：JS 异常被捕获、展开 `Object.getOwnPropertyNames(e)` 全部自有属性、打上 `pywebviewJavascriptError420` 标记；Python 侧识别标记、删除标记、抛 `JavascriptException(result)`。带 callback 的变体保证异常路径同样清回调注册表。

## 4. `promise_test`：异步回调全生命周期（226-250）

```python
script = 'new Promise(function (resolve) { window.resolveTestPromise = resolve })'
assert window.evaluate_js(script, callback) is None      # 同步返回 None
assert len(window._callbacks) == 1                        # 回调挂起中
window.evaluate_js('window.resolveTestPromise(42)')       # 外部 resolve
assert done.wait(10)
assert results == [42]
for _ in range(50):                                        # 轮询等清理
    if not window._callbacks: break
    time.sleep(0.1)
assert window._callbacks == {}                            # 回调完成后移除
```

锁定四件事：

1. **未决 Promise 的同步返回值是 `None`**（[window.py:546-547](../../pywebview/webview/window.py)：结果带 `pywebviewPromise420` 标记 → `return None`），同时 JS 侧 value 被替换成 `{{ pywebviewPromise420: true }}` 防止敏感 Promise 结果走同步通道；
2. **回调注册表挂起期间恰好一项**（uuid1 唯一 id）；
3. **resolve 后回调收到 stringify 过的 42**——注意 `callback` 里的 Android 分支：`android-webkit` 渲染器下回调收到的是脚本文本而非值，须在回调内再 `evaluate_js('21 * 2')` 比对（Android `ValueCallback` 通道差异，见 [API专题解析/11](../API专题解析/11-Android后端与jnius桥接.md)）；
4. **回调执行完注册项被移除**——用 50×0.1s 轮询容忍平台投递延迟，最终 `_callbacks` 必须干净。

## 5. test_run_js.py：raw 通道的边界（15-67）

四个测试对照 evaluate_js 的同款值：

```python
assert window.run_js('"this is only a test"') == 'this is only a test'
assert window.run_js('420') == 420
assert window.run_js("'420'") == '420'
```

`run_js`（[window.py:478-484](../../pywebview/webview/window.py)）是 `@_protected` + `@_before_load_call`、直接 `self.gui.evaluate_js(script, self.uid, False)`——**不包装、不 try/catch、不带 Promise 探测**。测试锁定的边界：

- `stringify_test` 是本文件的灵魂：页面里直接调 **`pywebview.stringify(obj)`**——这个函数只在注入了 api.js 的页面存在，等于变相断言「run_js 执行时 JS API 已注入（`_before_load_call` 只是等待页面加载，注入先于测试代码跑）」，且 `pywebview.stringify` 作为**公开可用的页面侧工具函数**返回标准 JSON 文本 `{"a":420}`。
- 三条值断言说明各平台后端对 raw 通道的返回做了「平台原生结果直传」——docstring 原话「Result of the code is not guaranteed to be returned and depends on the platform」；测试只覆盖能给出确定值的桌面后端。
- 与 evaluate_js 的差异合同：**evaluate_js 保证值、run_js 不保证**；run_js 的存在意义是绕开包装（脚本是完整程序而非表达式），`test_js_api_origins` 的 `wait_for_title` 等助手全用 run_js 轮询正源于此。

## 6. 两文件共用的 fixture 模式

```python
@pytest.fixture
def window():
    return webview.create_window('...', html='...<div id="node">TEST</div>...')
```

注意这个 fixture **没有** teardown 显式 destroy——窗口生命周期完全由 `run_test` 的 `_destroy_window` 事件驱动；而 `conftest.py` 的 `reload_webview` 负责清掉跨测试残留。`test_evaluate_js` 里 `node_test` 用的 `#node` 选择器与 `test_run_js` 共用同一页面骨架，是同页复用的最小成本设计。

## 7. 排错锚点

| 症状 | 定位 |
|---|---|
| `mixed_test` 的 `_callbacks == {}` 红 | 无 callback / 非 Promise 路径漏了注册表清理 |
| `pywebviewPromise420` 对象断言红 | `handle_promise` 段被无条件插入（脱离 callback 参数） |
| `exception_test` 不抛 JavascriptException | 包装脚本 catch 分支回归，或标记名被改 |
| `promise_test` 卡 10 秒超时 | `_asyncCallback` 投递链断（查 api.js `_jsApiCallback` 分发与平台 evaluate_js） |
| run_js 三值断言红 | 平台层 parse_json 分支行为改动 |
| `stringify_test` 红 | api.js 未注入（run_js 早于注入执行）或 `pywebview.stringify` 被改名 |
