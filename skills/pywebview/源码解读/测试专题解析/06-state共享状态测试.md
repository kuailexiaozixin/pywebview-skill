# 06 · 共享状态测试：`test_state.py`（505 行）

> 解析 [`tests/test_state.py`](../../pywebview/tests/test_state.py)——`State` 双向同步合同的行为验收。被测源码链：[API专题解析/08-shared-stateState](../API专题解析/08-shared-stateState.md)（`state.py` + `state.js` Proxy + `js_bridge_call` 的 state 分支）。这是测试专题里**矩阵最完整**的文件：Python→JS / JS→Python × 写 / 删 / 事件 × 属性式 / 字典式，全覆盖。

## 1. 测试矩阵总览

21 个测试按六个维度展开：

| 维度 | 测试 |
|---|---|
| 基础双向写 | `test_state`（Py→JS）、`test_state_from_js`（JS→Py）、`test_state_dict`（嵌套 dict）、`test_state_none`（None） |
| 启动前写 | `test_state_before_start`（`start()` 前赋值） |
| 持久化 | `test_persistence`（`load_html` + `load_url` 后状态仍在） |
| 删除 | `test_delete` / `test_delete_from_js` / `test_delete_none`（None 值可删、缺键异常语义） |
| 事件订阅 | `test_event_change` ×4（Py/JS 双向的 change/delete）、`test_event_change_from_js` / `test_event_delete_from_js`（JS 侧 addEventListener） |
| 字典式访问 | `test_state_dictionary_access/assignment/deletion/special_keys`、`test_state_mixed_access` |
| 字符串地狱 | `test_string_quotes` / `test_string_quotes_from_js`（引号/反斜杠/换行/Unicode/控制字符全谱） |

## 2. 基础双向与 None 语义（111-134）

```python
window.state.test = 420
assert window.evaluate_js('pywebview.state.test === 420')       # Py → JS
window.run_js('pywebview.state.test = 420')
assert window.state.test == 420                                 # JS → Py
```

- `state_none_test`：Python `None` 到 JS 变 **`null`**（不是 `undefined`）——锁定序列化方向 None↔null 的映射。这与 `delete_none_test` 的注释连起来读：历史上「存的 None」与「没这个键」不可区分，删除时抛异常而不是删——`delete_none_test` 就是那条 bug 的回归测试（162-186）：存 None 后 `del` 必须真的删除；且**缺键删除的异常类型区分**——属性式 `del window.state.missing` 抛 `AttributeError`，字典式 `del window.state['missing']` 抛 `KeyError`（这是 Python 内建对象的标准语义，State 必须对齐）。

## 3. `test_state_before_start`：start 前写入（22-24）

```python
window.state.test = 420      # ← 在 run_test 之前、start() 之前
run_test(webview, window, before_start_test)   # 断言 JS 侧可见
```

锁定 `State` 的**预填充**路径：GUI 未启动、JS 侧还不存在时，赋值先进 Python 侧 dict；`start()` 后注入 state.js，初始化时把整个 dict 推给页面（`should_update_js` 的「JS 未就绪只存不发」分支，见 [API专题解析/08](../API专题解析/08-shared-stateState.md)）。

## 4. `test_persistence`：导航后不丢（137-145）

`load_html` 与 `load_url('https://www.example.com')` 之后 `pywebview.state.test === 420` 依然成立。**真相之源是 Python 侧 dict**——页面侧的 `pywebview.state` 只是投影，每次导航后重新注入并从 Python 全量推送。注意与 [03-js_api_origins](03-js_api_origins来源校验测试.md) 的对照：**不可信 origin 的页面 State 是隔离的**（`window.state.secret` 到不了 spoof 页），但可信/白名单页面（example.com 在默认白名单）会收到全量状态——这两条测试合起来精确划出了 State 的信任边界。

## 5. 事件四重奏与 `wait_release` 模式（189-278）

四个事件测试共用同一骨架：

```python
lock = Lock(); exception = False
lock.acquire()
window.state += on_change                     # 订阅：State.__add__
window.state.test = 420                       # 触发
assert lock.acquire(3)                        # 等 handler 执行完（3 秒上限）
if exception: raise exception                 # 把线程内断言失败搬到主线程
```

三处设计：
1. **`window.state += handler`** 即 `State.__add__`，handler 收到 `(event, name, value)` 三参：`('change', 'test', 420)` 或 `('delete', 'test', 420)`。注意 **delete 事件也带 value**——删除的值随事件传递（274 行 JS 侧 delete 同样）。
2. **handler 内 `wait_release(lock)`**——释放主线程等待的锁。`wait_release`（[util.py:140-151](../../pywebview/tests/util.py)）先检查 `lock.locked()` 再释放，绕开「双重 release」异常。
3. **断言在 handler 线程里做，失败存进 `nonlocal exception`，主线程 `raise`**——GUI 回调线程里的异常不会让 pytest 直接看到，必须人工搬运。这是所有事件类测试的标准姿势。

四个变体（Py/JS × change/delete）确保 `js_bridge_call` 的 `pywebviewStateUpdate` / `pywebviewStateDelete` 两个分支在**两个方向**（JS 改动推给 Py 的订阅者、Py 改动经 evaluate_js 触发 JS 事件再回声）都活着。

## 6. JS 侧 addEventListener 与自跳过（281-299）

```python
window.run_js('pywebview.state.addEventListener("change", event => { if (event.detail.key !== "result") pywebview.state.result = `${...}` })')
window.state.test = 0
assert window.state.result == 'test: 0'
```

锁定 JS 侧事件细节：`event.detail.key` / `event.detail.value` 载荷结构；而注释揭示了**自跳过逻辑的必要性**——监听器往 state 写 `result`，写 `result` 又触发 change 事件，若不过滤自身键会**每层加深一级递归**，Python 被更新洪水淹没（且读取 `result` 时更新可能仍在路上）。这是 state.js 事件实现的真实陷阱说明书。

`event_delete_from_js_test` 同款：JS 监听 delete，Python 删 `test`，JS 收到后写 `result = 'test'`，Python 侧读回——**一次操作跨两轮桥接**（Py→JS delete 事件 + JS→Py state 更新）。

## 7. 字符串地狱（302-426）

两个测试是**State 专题最长的断言群**，方向相反：

- `string_quotes_test`：Python 写、JS 读回（单引号/双引号/混合/反斜杠路径/换行/制表符/回车/转义混合），外加 JS 写两种引号、Python 读回，最后一条**全特征往返**。
- `string_quotes_from_js_test`：JS 写、Python 读——覆盖**模板字面量**（反引号多行）、`\u` Unicode 转义（`'Unicode: Hello ❤️'`）、**null 字节与控制字符**（`\u0000`/`\u0001`/`\u0008`），以及 JS 侧写回 JS 侧读（`js_test` 断言，绕过 Python 中转验证 state.js 存储保真）。

存在意义：State 的值要穿越**三层字符串上下文**——Python `escape_string` 包装（evaluate_js 的 `eval("...")`）、JS 字符串字面量本身、JSON 序列化。任何一层转义错一处就红。控制字符用 `\u00XX` 写入而非裸字节，也说明值必须经得起 JSON 通道。

## 8. 字典式访问与特殊键（429-505）

- `mixed_access_test`：**属性式与字典式完全等价**——`window.state.attr_set` 与 `window.state['attr_set']` 读写同一存储；`keys()` / `len()` 也直接可用（State 是 dict 子类）。
- `dictionary_special_keys_test` 的关键攻击面：

```python
for key in ('item-count', 'full name', 'quoted"key\\value'):
    js_key = json.dumps(key)
    window.state[key] = 420
    assert window.evaluate_js(f'pywebview.state[{js_key}]') == 420
```

**带连字符、空格、引号、反斜杠的键**——这些键**不可能**用属性式访问（`state.item-count` 是语法错误），JS 侧必须用 `json.dumps` 生成合法下标表达式。`quoted"key\value` 同时考验 JS 字符串字面量转义与 Python `__setitem__` 的透传。删除侧再用 `Object.prototype.hasOwnProperty.call(...)` 确认真删干净（`is False` 而非 falsy——`evaluate_js` 返回 Python bool）。

## 9. 排错锚点

| 症状 | 定位 |
|---|---|
| `test_state_before_start` 红 | State 预填充/初始化推送（`should_update_js` JS 未就绪分支）回归 |
| `test_persistence` 红 | 导航后未重推全量状态（state.js 初始化） |
| `delete_none_test` 红 | None 值与缺键歧义回归（历史 bug） |
| 事件测试 3 秒超时 | `__add__` 订阅注册或 `js_bridge_call` state 分支投递断 |
| `event_change_from_js` 红但手测正常 | 自跳过（same-key skip）被去掉——注意先跑 3 次再定，更新洪水可能只是慢 |
| 特殊键断言红 | JS 侧键下标生成未走 `json.dumps` |
| 字符串地狱任一红 | 三层转义之一回归，按「哪一层字符丢失」定位层 |
