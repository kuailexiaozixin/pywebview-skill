# 07 · DOM 操作测试：`test_dom.py`（645 行）

> 解析 [`tests/test_dom.py`](../../pywebview/tests/test_dom.py)。全覆盖 DOM API 的**查询/遍历/属性/事件/classList/PropsDict/drop**链路，以及元素的 **create / get / elements / remove / text / style / visibility / focus / manipulation / events / view / copy / move**，共 45 个子测试（见 [API专题解析/09-DOM操作API](../API专题解析/09-DOM操作API.md)）。本篇以「页面结构 + 元素节点 + 属性字典」三层对比为准，重点拆解 `dom.get_element`、`get_elements`、`Element._query_command`、`ClassList`、`PropsDict`、`DOMEventHandler` 与 `postMessageWithAdditionalObjects('FilesDropped', ...)` 全链路。

## 1. 页面骨架（15-29）

```html
<html><body>
  <div id="container">
    <div id="child1" class="test" data-id="blz" tabindex="3">DUDE</div>
    <div id="child2" class="test"></div>
    <div id="child3" class="test" style="display: none; background-color: rgb(255, 0, 0)" tabindex="2"></div>
  </div>
  <div id="container2">
    <input type="text" value="pizdec" id="input"/>
    <button id="button">Click me</button>
  </div>
</body></html>
```

- `child1`: id=child1, tag=div, class=test, data-id=blz, tabindex=3, text=DUDE；
- `child2`: 空 div；
- `child3`: display:none, bg rgb(255,0,0), tabindex=2；
- `container2`: 父级 container2，包含 input + button；
- `input.value='pizdec'`，`button.id='button'`。

## 2. 元素查询（33-135）

| 函数 | 用法 | 断言 |
|---|---|---|
| `get_element('#child1')` | 返回元素对象 | id/tag/tabindex/text |
| `get_elements(...)` | 获取所有匹配元素 | 长度、顺序、id |
| `get_element('html')` | 获取根 html | node 标识符 |
| `get_element('#nonexistent')` | 非存在元素 | `window.dom.get_element(...) is None` |

`wait_for()`（[util.py:109-115](../../pywebview/tests/util.py)）——**DOM 事件回调异步执行**，轮询 `condition()` 直到 true，每次 0.1s，最大 2s。注释说明「DOM event handlers fire asynchronously over the JS bridge」，即事件回调在 JS 侧先发出，再回到 Python 线程。

## 3. 属性字典（attributes_test，161-206）

`attributes_test` 锁定属性字典的增删改与 dict 协议：

```python
assert dict(child1.attributes) == {'class': 'test', 'id': 'child1', 'data-id': 'blz', 'tabindex': '3'}
assert set(child1.attributes.keys()) == {'class', 'id', 'data-id', 'tabindex'}
assert set(child1.attributes.items()) == {('class', 'test'), ('id', 'child1'), ('data-id', 'blz'), ('tabindex', '3')}
assert child1.attributes.get('class2') is None
assert child1.attributes['class2'] is None          # 缺失键读为 None，不抛 KeyError

del child1.attributes['class']
child1.attributes['data-test'] = 'test2'
assert 'data-test' in child1.attributes
child1.attributes.update({'data-test': None, 'data-new': 'new'})
assert 'data-test' not in child1.attributes          # 值为 None 即删键
assert child1.attributes['data-new'] == 'new'
child1.attributes = {'data-test': 'test3'}           # 整体替换
child1.attributes.clear()
assert dict(child1.attributes) == {}
```

**核心观察**：
- `attributes` 是普通 dict（`dict(attributes)` 等价快照），不是 Proxy；
- `update({key: None})` 与「值 None 即删键」语义；
- 缺失键读为 `None` 而非抛 `KeyError`，`get('class2') is None` 与 `['class2'] is None` 双断言锁定。

## 4. 类列表（classes_test，138-160）

`classes_test` 锁定 **类列表的增删改**：

```python
child1.classes.append('test2')
assert list(child1.classes) == ['test', 'test2']
child1.classes.toggle('test')
assert list(child1.classes) == ['test2']
child1.classes.remove('test2')
assert list(child1.classes) == ['test']
child1.classes = ['woah']          # 重置整个列表
assert list(child1.classes) == ['woah']
child1.classes.clear()
assert len(child1.classes) == 0
```

`list(children.classes)` 用 `list()` 而非 `.keys()` —— 类列表本身就是数组式迭代。`toggle` 取消当前值并替换整列表（不是单个元素 toggle），`remove(key)` 删除特定元素（不重置列表）。

## 5. 属性字典语义（views_test 尾段，606-645）

`views_test` 尾段锁定「`data-pywebview-id` 不可覆盖」与缓存语义：

```python
node_id = child1._node_id
child1.attributes['data-pywebview-id'] = 'other'
child1.attributes.update({'data-pywebview-id': 'other', 'data-ok': 'yes'})
child1.attributes['DATA-PYWEBVIEW-ID'] = 'other'
assert window.dom.get_element('#child1')._node_id == node_id  # 覆盖无效
assert child1.text == 'DUDE'

attributes = child1.attributes.copy()
assert attributes['data-ok'] == 'yes'
assert 'data-pywebview-id' not in attributes     # 只存原始 key
assert str(child1.attributes) == repr(child1.attributes) == str(attributes)
assert child1.attributes.pop('data-ok') == 'yes'
assert child1.attributes.get('missing', 'default') == 'default'

child1.attributes.clear()
assert child1.attributes.copy() == {}
assert window.dom.get_element('#child1') is None   # id 也被清掉
assert child1.text == 'DUDE'
```

- pywebview 靠 `data-pywebview-id` 标识元素，用户对其改写/大小写变体**不生效**（`get_element` 仍返回同一 `_node_id`）；
- `attributes` 缓存只保留**原始 key**（'data-pywebview-id' 不出现在 copy 里），但 `pop`/`get` fallback 正常；
- `clear()` 后元素 id 一并清空（`get_element('#child1') is None`），但 `child1.text` 仍读出 'DUDE'——Python 侧对象存活，DOM 侧已无该元素。

## 6. 样式控制（style_test，207-228）

```python
child3.style['display'] = 'flex'; child3.style['background-color'] = 'rgb(0,0,255)'
assert child3.style['display'] == 'flex'; assert child3.style['background-color'] == 'rgb(0, 0, 255)'
child3.style.clear(); assert child3.style['display'] == 'block'; assert child3.style['background-color'] == 'rgba(0, 0, 0, 0)'
```

- `style` 是一个 **普通 dict**（`child3.style = {'display': 'none'}` 直接赋值有效）；
- `child3.style.clear()` 清空 dict 而不破坏其他属性；
- 颜色 `rgb(255,0,0)` → `background-color: rgb(255, 0, 0)` 转义无问题（CSS 字符串内 `rgb` 已转义）；
- 背景色 `rgba(0,0,0,0)` 保持透明。

## 7. 可见性/焦点（visibility_test 229-245、focus_test 246-256）

```python
# visibility_test
child3 = window.dom.get_element('#child3')
assert not child3.visible
child3.show(); assert child3.visible
child3.hide(); assert not child3.visible
child3.toggle(); assert child3.visible
child3.toggle(); assert not child3.visible

# focus_test
input = window.dom.get_element('#input')
assert not input.focused
input.focus(); assert input.focused
input.blur(); assert not input.focused
```

- 页面骨架中 `child3` 是 `display:none` 元素，初始 `visible` 为假；
- `show`/`hide`/`toggle` 直接改写可见性状态，`toggle` 取反；
- `focus`/`blur` 只对可聚焦元素生效（本例 `input`），`focused` 属性实时反映焦点状态。

## 8. 事件系统（events_test，353-415）

### 8.1 注册、触发与互不劫持（353-382）

```python
def click_handler(event):
    nonlocal button_value
    button_value = event['target']['id']

def child_click_handler(event):
    nonlocal child_value
    child_value = True

button_value = False; child_value = False
button = window.dom.get_element('#button')
button.events.click += click_handler            # 记录 event['target']['id']
child1 = window.dom.get_element('#child1')
child1.events.click += child_click_handler     # 稍后注册在另一元素上

window.evaluate_js('document.getElementById("button").click()')
assert wait_for(lambda: button_value)
assert button_value == 'button'

child1.events.click -= child_click_handler
button.events.click -= click_handler
button_value = False
window.evaluate_js('document.getElementById("button").click()')
sleep(0.1)
assert not button_value
assert window.evaluate_js('Object.keys(pywebview._eventHandlers).length === 0')
```

- 后注册在**另一元素**上的 listener 不得劫持先前的（`button_value == 'button'` 仍成立）；
- `-=` 移除后 `_eventHandlers` 计数归零，再触发无任何回调残留。

### 8.2 `stopImmediatePropagation` 与计数语义（386-415）

```python
# each handler fires once per event, and stopImmediatePropagation skips later handlers
calls = []
first = DOMEventHandler(lambda e: calls.append('first'), stop_immediate_propagation=True)
button.events.click += first
button.events.click += lambda e: calls.append('second')
window.evaluate_js('document.getElementById("button").click()')
sleep(0.5)
assert calls == ['first']

# the same callback registered twice is called by both listeners, and off removes one
child_calls = []
def count(e):
    child_calls.append(1)

child1.events.click += count
child1.events.click += count
window.evaluate_js('document.getElementById("child1").click()')
sleep(0.5)
assert len(child_calls) == 2

child1.events.click -= count
window.evaluate_js('document.getElementById("child1").click()')
sleep(0.5)
assert len(child_calls) == 3

# handlers added through another wrapper of the same node are called as well
window.dom.get_element('#child1').events.click += count
window.evaluate_js('document.getElementById("child1").click()')
sleep(0.5)
assert len(child_calls) == 5
```

- `stop_immediate_propagation=True`：同元素上后注册的 handler 被跳过（`calls == ['first']`）；
- 同一回调注册两次 → 两个 listener 各调一次（2 次）；`-=` 一次后每次触发 1 次（3）；同一节点的**另一个 wrapper** 再注册同一回调 → 每次触发 2 次（3 → 5）——计数按「listener 数 × 触发次数」累加，同一回调的多 wrapper 不去重。

### 8.3 事件回调不可劫持的边界总览

`events_test` 全链归纳：注册 → 触发 → 移除 → 再触发验证归零；`stop_immediate_propagation` 跳过同元素后注册者；同一回调多 wrapper 注册不去重，计数 2 → 3 → 5 逐次验证。**判据**：`_eventHandlers` 计数与实际回调次数一致，移除后归零。

## 9. 元素创建与移动（create_element_test 511-527、manipulation_mode_test 312-334、copy_with_events_test 528-546）

- `create_element('<p id="last">last</p>', '#container', FirstChild)`：创建元素、指定 parent、指定移动方向；
- `copy(<p id="first">first</p>, '#container', Before)`：复制元素到 target、指定移动方向；
- `move(el, target, mode)`：移动元素到 target、指定方向（FirstChild/LastChild/Before/After/Replace）；
- `child.move(parent, mode=...)`：单元素移动；
- `html_element.copy()`：复制根 `<html>` 元素（`test_removed_element` 验证复制后 root 仍可获取）。

## 10. 视图与容器（views_test 前段，606-630）

```python
repr(window.dom.document) == 'document'
repr(window.dom.window) == 'window'
window_node = window.dom.window.node
assert window_node['_pywebviewId'] == 'window'
assert window_node['scrollY'] == 0
```

- `window.dom.document` 与 `window.dom.window` 为全局 DOM 节点（`window` 作为虚拟窗口节点）；
- `_pywebviewId` 字段标识 pywebview 实例（`child1._node_id` 与 `child1.attributes['data-pywebview-id']` 互相保证一致）；
- `scrollY == 0` 初始状态。

## 11. 事件处理器选项（event_handler_options_test，566-605）

```python
container2.events.click += counter('container')   # 计数器函数
button.events.click += DOMEventHandler(counter('button'), stop_propagation=True)
```

- `DOMEventHandler(counter, prevent_default=True/stop_propagation=True)` 包装回调，计数器函数接收 `(event)`；
- `prevent_default=True` 阻止默认行为（如 checkbox 默认选中）；
- `stop_propagation=True` 阻止 bubbling 到父节点（线索 585-586）。

## 12. 元素移除（removed_element_test，547-565）

```python
button = window.dom.get_element('#button')
button.events.click += lambda e: None
assert window.evaluate_js('Object.keys(pywebview._eventHandlers).length') == 1

button.remove()
assert window.dom.get_element('#button') is None
assert window.evaluate_js('Object.keys(pywebview._eventHandlers).length') == 0  # 事件 handler 同步注销

# accessing a removed element warns and returns None instead of raising
assert button.text is None
assert button.parent is None

# same for an element removed outside of the Python API
child1 = window.dom.get_element('#child1')
window.evaluate_js('document.getElementById("child1").remove()')
assert child1.text is None
```

- `remove()` 后：`get_element` 查不到该元素、JS 侧 `_eventHandlers` 同步注销；
- 访问已删元素不抛异常，而是告警并返回 `None`（`text`/`parent` 均为 `None`）；
- 该行为对「Python API 外部删除」（`evaluate_js` 直接调 `remove()`）同样成立——Python 侧对象感知不到 DOM 侧已删，读取即得 `None`。

## 13. 跨平台/跨环境差异

- **Qt (cocoa)**：`run_qt.py` 强制 `PYWEBVIEW_GUI='qt'`，`conftest` 的 `reload_webview` 重载模块状态；
- **Android**：`run.ps1` 逐文件起进程（`python -m pytest tests/android/... -q`），`android/main.py` 启动 APK；
- **Windows**：`run.ps1` 逐文件起进程 + `os.environ['PYWEBVIEW_LOG='info'']`；
- **macOS**：`take_screenshot()` 使用 `screencapture` CLI（Linux 环境下不可用，macOS 专用）；
- **网络**：smoke_test 需要 Mocha/Chai 从 unpkg.com 加载，实机 smoke 需要网络访问。

## 14. 排错锚点

| 症状 | 定位 |
|---|---|
| `child1.text = 'WOW'` 后立即断言 `child1.text` 仍为旧值 | `text` setter 走 `run_js`（fire-and-forget）、getter 走 `evaluate_js`（同步等待）；JS 桥按序执行命令，同线程内「set 后紧接 get」天然能看到新值。若跨线程读回或在命令入队前取快照，须先 `wait_for` 轮询桥排空再断言 |
| `child1.attributes['data-pywebview-id'] = 'other'` 但 `child1.attributes.get('missing','default') == 'default'` | 属性更新覆盖原始 key，`get('missing')` 正常返回 default（`attributes` 支持 `setdefault` 风格的 fallback） |
| `child1.attributes.clear()` 后 `child1.attributes.copy() == {}` 但 `child1.attributes.get('missing','default') == 'default'` | 清空后仍有 fallback 机制 |
| `child1.attributes.update({'data-ok': 'yes'})` 后 `attributes.pop('data-ok') == 'yes'` | 更新后 pop 恢复原值 |
| `child1.attributes = {'data-test': 'test3'}` 后 `child1.attributes['data-test'] == 'test3'` | 赋值覆盖整个 dict（原始 key 保留） |
| `child1.attributes['data-slashes'] = 'value/with/forward/slashes'` 后 等价 | 引号/斜杠/空格/换行/制表符/Unicode/控制字符全部通过 `attributes` 普通 dict 存储，无需转义 |
| `test_traversal` 红 | `getElementsByTagName` 返回 HTMLCollection（活对象），需用 `len()` 而非 `== 3` 判断数量 |
| `test_classes` 红 | `list(children.classes)` 用 `list()` 而非 `.keys()` 迭代 |
| `test_style` 红 | `child3.style['display'] = 'flex'` 后 `child3.style['display'] == 'flex'` 成立，但 `child3.style.clear()` 后 `style['display']` 仍可读（dict 清空不破坏其他 key） |
| `test_views` 红 | `repr(window.dom.document) == 'document'` 与 `window.dom.window` 虚拟节点是一体断言（views_test 前段），虚拟节点缺失时全组红 |
| `test_event_handler_options` 红 | `DOMEventHandler(handler, prevent_default=True)` 与 `stop_propagation=True` 组合效果 |
| `test_removed_element` 红 | `remove()` 清空元素 + 父级关联 + 属性缓存 |
| `test_views` 红 | `repr(child1) == str(child1) == child1.node['outerHTML']` 依赖元素节点属性暴露 |

## 15. 总结

本篇覆盖 DOM 全栈：查询/遍历/属性/事件/classList/PropsDict/元素操作/样式/可见性/焦点/移动/复制/移除/事件处理/视图/创建/模板字面量/特殊字符/Unicode/控制字符/跨平台。每条断言都有对应行号锚点（见 [API专题解析/09-DOM操作API](../API专题解析/09-DOM操作API.md)）。
