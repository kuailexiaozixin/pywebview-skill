# 04 · 序列化测试：`test_serialization.py`（96 行）

> 解析 [`tests/test_serialization.py`](../../pywebview/tests/test_serialization.py)。`evaluate_js` 的**返回值 JS→Python 反序列化**（`api.js` 的 `stringify` + `util.js_bridge_call` 的 `parse` 路径）在这里锁定。被测函数链见 [API专题解析/04](../API专题解析/04-evaluate_js与run_js双通道.md)。

## 1. 测试页面构造（7-46）

`test_values` 表驱动的 9 类值由 `json.dumps` 生成 `var x = ...` 声明，拼进页面 `<script>`。**页面侧直接是 JS 值，绕开 Python→JS 方向，专测 JS→Python**。额外注入三组手工构造的值：

```javascript
var circular = {key: "test"}; circular.circular = circular   // 环引用
var testObject = {id: 1}
var nonCircular = [testObject, testObject]                    // 重复引用（非环）
var nodes = document.getElementsByTagName("div")              // HTMLCollection（活对象）
```

表里的值本身就是精心设计的对照项：
- `length_object = {'length': 0, 'key': 'value'}`——有 `length` 属性但**不是**数组（注释明说 "objects with a length property are not array-like"）；
- `indexed_object = {'0': 'value', 'length': 1}`——带数字索引 + length，长得像数组，但必须保持 dict。

## 2. `serialization`：基本类型往返（64-80）

对 9 类值 `window.evaluate_js(name)` 后逐一 `assert result == expected_value`。之后四条手工断言各锁一个特殊分支：

```python
assert window.evaluate_js('(function () { return arguments })(1, 2)') == [1, 2]
```
**`arguments` 对象 → list**。`arguments` 无 `Symbol.iterator`（旧式类数组），必须靠 `Array.prototype.slice` 思路的识别逻辑。

```python
assert window.evaluate_js('new Uint8Array([1, 2])') == [1, 2]
```
**TypedArray → list**。二进制视图必须展开成值序列，不能变成 `{'0':1, '1':2}` 之类。

```python
assert window.evaluate_js('var a = [1, 2]; a.map = "metadata"; a') == [1, 2]
```
**污染过原型的数组仍是数组**——序列化器用鸭子判定（有 `map` 字段就当 object）会在此翻车；`length_object`/`indexed_object` 与本条构成「类数组判定」的三向压力测试：真数组带垃圾字段要认，非数组带 length 要拒。

```python
script = """(function () {
    var frame = document.createElement('iframe');
    document.body.appendChild(frame);
    var value = frame.contentWindow.JSON.parse('{"length": 0, "key": "value"}');
    frame.remove();
    return value;
})()"""
assert window.evaluate_js(script) == {'length': 0, 'key': 'value'}
```
**跨 realm 对象**：iframe 已 remove，但对象来自另一个 JS realm。断言其字段不丢——锁定序列化器不能依赖「对象属于当前 realm 的构造函数」（`instanceof Array` 在跨 realm 下为 false，此测试封死这条路）。

## 3. `circular_reference`：环与重复引用（83-88）

```python
result = window.evaluate_js('circular')
assert result == {'key': 'test', 'circular': '[Circular Reference]'}
```

**环引用**：第二层出现字符串占位 `'[Circular Reference]'`——锁 `api.js` `stringify` 的已见对象集合（WeakSet 类机制）在撞环时写占位而不是栈溢出。

```python
result = window.evaluate_js('nonCircular')
assert result == [{'id': 1}, {'id': 1}]
```

**重复引用（非环）**：同一对象出现在数组两个位置，**两个位置都要完整展开**——「去重优化」会让两者变成同一引用的占位，此断言封死。环判定必须是「祖先链上的重逢」而非「见过的对象」。

## 4. `dom_serialization`：DOM 活对象（91-96）

`document.getElementsByTagName("div")` 返回 HTMLCollection（3 个 div，含一个嵌套 h1 的）。断言：

```python
assert len(result) == 3
assert result[0]['innerText'] == '1'
assert result[1]['innerText'].strip() == 'THIS IS ONLY A TEST'
assert result[2]['innerText'] == '3'
```

锁定的点：
- **HTMLCollection（非数组、有 length、活绑定）→ list of dicts**——DOM 元素按「自有可枚举属性展开成对象」处理；
- 元素展开包含 `innerText` 等**接口属性**，且**不 trim**（`result[0]` 直接等值、`result[1]` 要 `.strip()`——源 HTML 里 h1 前后有换行空白，说明序列化保真原样文本，这条断言的 strip 是测试对源页面的适配而非序列化行为）；
- `nodes` 在页面加载时求值，DOM 树已稳定——活对象在序列化瞬间快照，不测后续 DOM 变更联动。

## 5. 覆盖面边界

本文件**只测 evaluate_js 回程**（JS→Python）。Python→JS 方向（`js_api` 返回值与参数传递）的序列化在 [01-js_api桥接测试](01-js_api桥接测试.md) 以行为形式覆盖；`test_util.py` 里再以纯函数级补序列化器单元（见 [16](16-test_util.py_辅助函数测试专题.md)）。日期、NaN、Infinity 等边界未在此文件出现——`evaluate_js` 包装脚本的 stringify 对它们的处理属于实现自由度，上游未设合同。

## 6. 排错锚点

| 症状 | 定位 |
|---|---|
| `arguments`/`Uint8Array` 断言红 | `api.js` `stringify` 的类数组识别分支回归 |
| `a.map = "metadata"` 红 | 序列化器改成了鸭子判定（检查 `map`/`length` 字段而非迭代协议） |
| 跨 realm 断言红 | 序列化器用了 `instanceof`/constructor 判定 |
| 环引用栈溢出而非占位 | 已见集合在 stringify 里被移除 |
| 重复引用变占位 | 环判定从「祖先链」误改成「全局已见」 |
