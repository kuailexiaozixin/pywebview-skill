# 04 · evaluate_js() 与 run_js() 双通道

> 核心：[`window.py: evaluate_js()`](../../pywebview/webview/window.py)、[`platforms/edgechromium.py: evaluate_js()`](../../pywebview/webview/platforms/edgechromium.py)、[`platforms/webview2core.py`](../../pywebview/webview/platforms/webview2core.py)。

## 1. run_js —— 原样执行、不保证有返回值（window.py:477-484）

```python
@_protected
@_before_load_call
def run_js(self, script: str) -> Any:
    return self.gui.evaluate_js(script, self.uid, False)
```

- 装饰器是 ``@_before_load_call``：只需 ``before_load`` 事件已设置，不等待页面加载完成 —— 这是 pywebview 内部用于注入 ``pywebview`` 对象的通道。
- 传给后端的第三个参数是 ``parse_json=False``：后端**不**尝试把结果 JSON 解析回来，也**不**保证有结果。

## 2. evaluate_js —— 同步取值 + Promise 支持（window.py:486-557）

```python
@_protected
@_api_call('loaded', needs_page=True)
def evaluate_js(self, script: str, callback: Callable[..., Any] | None = None) -> Any:
    unique_id = uuid1().hex
    android = self.gui.renderer == 'android-webkit'
    return_result = (
        'return pywebview.stringify(value);' if android else 'pywebview.stringify(value);'
    )
    if callback:
        self._callbacks[unique_id] = callback
        handle_promise = f"""
            if (pywebview._isPromise(value)) {{
                value.then(function evaluate_async(result) {{
                    pywebview._asyncCallback(pywebview.stringify(result), "{unique_id}")
                }}).catch(function evaluate_async(error) {{
                    pywebview._asyncCallback(pywebview.stringify(error), "{unique_id}")
                }});
                value = {{ pywebviewPromise420: true }};
            }}
        """
    else:
        handle_promise = ''
    escaped_script = f"""
        var value;
        try {{
            value = eval("{escape_string(script)}");
            {handle_promise}
        }} catch (e) {{
            value = {{
                name: e.name,
                pywebviewJavascriptError420: true,
            }}
            var keys = Object.getOwnPropertyNames(e);
            keys.forEach(function(key) {{ value[key] = e[key] }})
        }}
        {return_result};
    """
    if android:
        escaped_script = f"(function() {{ {escaped_script} }})()"
    result = self.gui.evaluate_js(escaped_script, self.uid, True)
    if callback:
        if isinstance(result, dict) and result.get('pywebviewPromise420'):
            return None
        if result is not None:
            self._callbacks.pop(unique_id, None)
    if isinstance(result, dict) and result.get('pywebviewJavascriptError420'):
        del result['pywebviewJavascriptError420']
        raise JavascriptException(result)
    return result
```

逐层拆解：

1. **脚本包装**：把用户脚本放进 ``eval("...")`` 里，支持"最后一个表达式作为返回值"，无需写 ``return``。
2. **escape_string**：把脚本里的引号、换行、行分隔符（`\u2028` / `\u2029`）转义，防止 JS 字符串断裂（见 [`util.py: escape_string`](../../pywebview/webview/util.py)）。
3. **Promise 分支**：若脚本返回 Promise 且传了 ``callback``，页面侧在 Promise resolve/reject 时经 ``pywebview._asyncCallback`` 回传（见 [`js/api.js`](../../pywebview/webview/js/api.js)），Python 侧把 ``{{pywebviewPromise420: true}}`` 作为占位返回，真正的值由异步回调触发。
4. **异常回传**：页面抛出的 JS 异常被捕获进 ``value`` 对象，附带 ``pywebviewJavascriptError420: true``，Python 侧识别后删除该标记并抛 ``JavascriptException(result)``。
5. **返回值序列化**：页面侧最后一句 ``pywebview.stringify(value)`` 把任意 JS 值转为 JSON 字符串（见 [05](05-expose与JS桥全链路.md) 的 ``stringify`` 实现分析）。
6. **Android 特殊分支**：Android WebView 的 ``evaluateJavascript`` 需要整个脚本包在 IIFE（立即执行函数）里，且用 ``return`` 才能拿到 ``stringify`` 的值。

## 3. WebView2 后端的 evaluate_js（edgechromium.py:114-154）

```python
def evaluate_js(self, script: str, parse_json: bool):
    if self.on_ui_thread():
        if not parse_json:
            # run_js() needs no result, and before_show runs before WebView2 is initialized
            self.webview.ExecuteScriptAsync(script)
            return None
        self.raise_if_in_navigation_completed('evaluate_js')

    def _callback(res):
        nonlocal result
        if parse_json and res is not None:
            try:
                result = json.loads(res)
            except Exception:
                result = res
        else:
            result = res
        semaphore.release()

    result = None
    semaphore = Semaphore(0)
    unique_id = uuid1().hex
    self.js_results[unique_id] = {'semaphore': semaphore}

    try:
        self.webview.Invoke(
            Func[Object](
                lambda: self.webview.ExecuteScriptAsync(script).ContinueWith(
                    Action[Task[String]](lambda task: _callback(json.loads(task.Result))),
                    self.syncContextTaskScheduler,
                )
            )
        )
        wait(semaphore, self.webview)
    except Exception:
        logger.exception('Error occurred in script')
        semaphore.release()
    finally:
        del self.js_results[unique_id]

    return result
```

底层细节：

1. **UI 线程调度**：``self.webview.Invoke(Func[Object](...))`` 把 ``ExecuteScriptAsync`` 提交到 WinForms UI 线程执行 —— WebView2 控件必须在创建它的线程上操作。
2. **异步转同步**：``Semaphore(0)`` 阻塞调用线程，直到 ``ContinueWith`` 的 ``_callback`` 触发 ``semaphore.release()``，实现同步等待。
3. **wait() 的消息泵**：见 [`edgechromium.py: wait()`](../../pywebview/webview/platforms/edgechromium.py)，在 ``edgechromium.py:54-63``；若调用线程恰好是 UI 线程，则用 ``Application.DoEvents()`` 泵消息，避免 UI 冻结（这正是阻塞 handler 能工作的原因）。
4. ``parse_json=True`` 时 ``ExecuteScriptAsync`` 返回的字符串再 ``json.loads`` 一次，还原 Python 对象。
5. ``parse_json=False``（``run_js`` 通道）在 UI 线程上直接 fire-and-forget，不等待结果。

## 4. in_navigation_completed 与死锁防范（edgechromium.py:428-438）

```python
def in_navigation_completed(self):
    # before_load runs inside NavigationCompleted, and WebView2 does not deliver async results
    # to a message loop nested in one of its own event handlers
    return self._in_navigation_completed and self.on_ui_thread()

def raise_if_in_navigation_completed(self, api_name):
    if self.in_navigation_completed():
        raise RuntimeError(
            f'{api_name}() cannot be called from a before_load handler on EdgeChromium. '
            'Call it from another thread.'
        )
```

- ``on_navigation_completed`` 会置位 ``_in_navigation_completed = True``，随后调用 ``inject_pywebview()``（内部触发 ``before_load``）。
- 在 ``before_load`` handler 内同步调用 ``evaluate_js()`` 时，WebView2 的异步结果无法在嵌套消息循环里送达 → 死锁。因此后端显式抛错，引导用户把调用移到别的线程。

## 5. 依赖关系图

```text
window.evaluate_js(script, callback=None)
 ├─ _api_call('loaded', needs_page=True)  → 等 loaded 事件
 ├─ escape_string(script)                 → util.py:1105
 ├─ 构造 escaped_script（eval + Promise + 异常捕获 + stringify）
 └─ gui.evaluate_js(escaped_script, uid, parse_json=True)
     ├─ webview.Invoke(ExecuteScriptAsync)  → UI 线程
     ├─ ContinueWith → _callback(json.loads) → semaphore.release()
     └─ wait(semaphore, webview)            → 消息泵（若在 UI 线程）
```

## 6. 常见排错锚点

| 现象 | 源码位置 |
|---|---|
| ``evaluate_js() cannot be called before the page has loaded``（blocking handler 内） | window.py:488-492 |
| ``evaluate_js() cannot be called from a before_load handler on EdgeChromium`` | edgechromium.py:433-438 |
| ``JavascriptException: {name: ..., message: ...}``（页面 JS 异常） | window.py:554-556 |
| ``run_js`` 无返回值 | window.py:477-484 + edgechromium.py:114-119（fire-and-forget） |
| ``Main window failed to start`` | window.py:74（`event.wait(20)` 超时） |
