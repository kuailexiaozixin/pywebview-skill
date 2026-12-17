# pywebview-react-boilerplate 深度解读

> 本目录收录的 8 个示例中，这是**入门基准**——最精简的 pywebview + React 工程样板。它麻雀虽小，却把"Python 起窗、JS 消费、state 跨语言同步、打包跨平台"四件事的最小闭环走通。
> 项目本体：[../pywebview-react-boilerplate/](../pywebview-react-boilerplate/)　|　项目 README：[../pywebview-react-boilerplate/README.md](../pywebview-react-boilerplate/README.md)
> 上游：[`r0x0r/pywebview-react-boilerplate`](https://github.com/r0x0r/pywebview-react-boilerplate) @ `355d559`（上游完整快照，可 `../../scripts/sync_upstream.py` 更新）

## 一、它解决什么问题

一个 pywebview 桌面应用要把三件事缝合起来：① Python 侧开一个原生窗口并加载前端；② 前端（这里用 React）能调用 Python 方法、能读到 Python 推送过来的数据；③ 打包后在没有开发服务器的机器上运行。这个 boilerplate 用**约 60 行 Python + 两个 React Hook**给出最小可行解，是理解 pywebview 数据流的最佳起点。

## 二、架构分层

```
Python 进程
├── index.py
│   ├── Api 类           → js_api，暴露 3 个方法给 JS
│   ├── get_entrypoint() → 定位 gui/index.html（开发/冻结两条路径）
│   ├── set_interval 装饰器 → 起 daemon 线程周期性写 window.state
│   └── __main__         → create_window + events.loaded + start
└── gui/index.html       → Vite 构建的 React 单页
    └── src/hooks/pythonBridge.js → usePythonState / usePythonApi
```

关键点：**Python 是唯一的服务端和窗口宿主，React 只是被 `create_window` 加载的静态页面**。没有 HTTP 后端、没有 js_api 之外的通信通道。

## 三、核心机制链：一次 state 变化如何到达 React

沿一条 `window.state.ticker` 的生命周期走，这条链暴露了 pywebview 跨语言状态同步的完整时序：

1. **启动注册**（`index.py` 末尾）：`window = webview.create_window('pywebview-react boilerplate', entry, js_api=Api())`。注意 `entry` 不是写死路径，而是 `get_entrypoint()` 的返回值。
2. **入口探测**（`get_entrypoint`）：按 `exists('../gui/index.html')` → `exists('../Resources/gui/index.html')`（py2app 冻结布局）→ `exists('./gui/index.html')` 的顺序找第一个存在的路径，全不存在则抛异常。这是一个**开发/打包环境自适配**的最小模式——源码运行时和 PyInstaller/py2app 冻结后 HTML 的相对位置不同。
3. **周期性生产数据**（`@set_interval(1)` 装饰 `update_ticker`）：`set_interval` 返回一个装饰器，被装饰函数调用时创建 `threading.Event()`，起一个 daemon 线程跑 `while not stopped.wait(interval): function(...)`，并返回这个 `stopped` 事件作为"停止句柄"。`update_ticker(window)` 每 1 秒执行 `window.state.ticker = int(time())`。
   - **为什么用 `stopped.wait(interval)` 而非 `time.sleep(interval)`**：Event.wait 在收到 stop 信号时立即返回 True 退出循环，sleep 则必须等满间隔——这让后台任务可被即时叫停。
   - **为什么 daemon=True**：主线程（GUI 循环）退出时不等这个线程，否则窗口关了进程还挂着。
4. **触发时机**（`window.events.loaded += lambda: update_ticker(window)`）：把"启动周期任务"挂在 `loaded` 事件上，而不是建窗时就调用——确保页面和桥都已就绪。这是 pywebview 时序纪律的标准做法。
5. **跨语言投递**：`window.state.ticker = ...` 触发 pywebview 内部的 state 同步机制（Python 侧 `state.py` 的 `__setitem__` → `evaluate_js` 注入 JS），把值送到 `pywebview.state`。
6. **React 侧订阅**（`usePythonState` Hook）：
   - `useEffect(() => { if (window.pywebview) subscribeToState(); else window.addEventListener('pywebviewready', subscribeToState); }, [])`。
   - 这个判断处理了**竞态**：如果 Hook 挂载时桥已经注入，直接订阅；否则等 `pywebviewready`。这正对应 [02 JS↔Python 桥接](../../references/02-js-python-bridge.md) 强调的"必须等 pywebviewready"。
   - 订阅体 `window.pywebview.state.addEventListener('change', function(event) { setPropValue(event.detail.value) })`——从 `event.detail.key/value` 取变更内容，触发 React 重渲染。

**链条结论**：`daemon 生产线程 → window.state 赋值 → pywebview 内部 evaluate_js → JS state change 事件 → React setState`。任何一环的时序错误（比如在 loaded 前写 state、在 pywebviewready 前订阅）都会导致数据丢失且无明显报错。

## 四、另一条链：JS 调用 Python

`Api` 类三个方法各有分工：
- `fullscreen()` → `webview.windows[0].toggle_fullscreen()`：演示**全局窗口列表**用法，JS 无需持有 window 引用。
- `save_content(content)` → `webview.windows[0].create_file_dialog(webview.SAVE_DIALOG)`：演示**原生文件对话框**；`if not filename: return` 处理用户取消（对话框返回 None）；拿到的是元组，取 `[0]` 写文件。对应 [04 原生交互](../../references/04-native-interaction.md) 的对话框签名与取消语义。
- `ls()` → `os.listdir('.')`：最简单的返回值演示。

JS 侧 `usePythonApi(apiName, apiContent)` 是一个**非 Hook 风格的窄封装**：`window.pywebview.api = window.pywebview.api || {}; window.pywebview.api[apiName](apiContent)`——先确保 api 对象存在，再按方法名动态调用。注意它**没有处理 pywebviewready**，因此调用方需自行保证桥已就绪（这是该 boilerplate 的一个薄弱环节，见第八节）。

## 五、设计思想与原则

1. **最小闭环优先**：不引入后端框架，用 state 同步 + js_api 覆盖全部双向通信需求，适合做教学起点。
2. **环境自适配不写死路径**：`get_entrypoint()` 的三路径探测是"同一份代码跑开发态和打包态"的简洁解法。
3. **后台任务与 UI 解耦**：`@set_interval` 把周期逻辑隔离在 daemon 线程，通过 state 单向推送，不阻塞 GUI。
4. **Hook 封装消费端**：把"订阅 state""调用 api"包成 React Hook，让组件层不必感知 pywebview 细节。

## 六、pywebview API 精解

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(title, url, js_api)` | 三参数基本形态 | `url` 是本地 HTML 相对路径；`js_api=Api()` 传实例而非类 |
| `events.loaded +=` | 挂载周期任务启动 | `loaded` 在页面加载完成后触发，晚于 `shown` |
| `webview.windows[0]` | 全局访问主窗 | 索引 0 是 master 窗口（第一个创建的） |
| `window.state.x = v` | 每秒写 ticker | 6.0+ 内置跨语言状态；仅顶层属性自动同步 |
| `toggle_fullscreen()` / `create_file_dialog()` | 全屏切换 / 保存对话框 | 都是 Window 实例方法，需经 `windows[0]` 拿到 |
| `webview.start()` | 无参最简启动 | 默认 gui 链：Windows=WebView2、macOS=cocoa、Linux=gtk |

## 七、可借鉴实践

- 需要"定时推送数据到前端"时，直接复用 `set_interval` 装饰器模式（`Event.wait` + daemon 线程 + 返回停止句柄）。
- 前端订阅一律走 `if (window.pywebview) ... else addEventListener('pywebviewready', ...)` 的竞态安全带。
- 打包多平台时，用"路径存在性探测"代替平台判断来决定资源位置，更健壮。

## 源码级机制链：一次 state 同步的完整路径

沿 `index.py` 的真实调用链串起"Python 每秒写 state → React 读 state"的闭环，每个环节落到源码行：

1. **定时器装配**（`src/index.py:40-57`）：`set_interval(interval)` 返回装饰器；被装饰函数 `update_ticker` 体内用 `threading.Event` 的 `stopped.wait(interval)` 做可中断 sleep，`threading.Thread(target=loop, daemon=True)` 起后台线程。关键：`while not stopped.wait(interval)` 让停止信号与定时等待合并成一个原子等待，避免单独 sleep 无法中断。

```python
# src/index.py:42-52（真实摘录）
def wrapper(*args, **kwargs):
    stopped = threading.Event()
    def loop():  # executed in another thread
        while not stopped.wait(interval):  # until stopped
            function(*args, **kwargs)
    t = threading.Thread(target=loop)
    t.daemon = True  # stop if the program exits
    t.start()
    return stopped
```

2. **写 state**（`src/index.py:60-62`）：`@set_interval(1)` 装饰的 `update_ticker(window)` 每秒执行 `window.state.ticker = int(time())`。这一步经 pywebview 的 `State.__setitem__` 注入 JS 侧。

3. **触发时机**（`src/index.py:66-67`）：`create_window(..., js_api=Api())` 建窗后，`window.events.loaded += lambda: update_ticker(window)` —— **定时器不是装饰时就跑**，而是等 `loaded` 事件后才手工启动第一次（否则 window 还没就绪）。这是"桥接就绪时序"的最简实例。

4. **JS 侧消费**：React 端 `usePythonState` 轮询 `pywebview.state.ticker`（见前端源码）；状态同步是"Python 推 + JS 读"的单向链，没有 JS→Python 回填。

**链条结论**：`loaded 事件门 → daemon 定时线程 → window.state 赋值 → JS 轮询读取`。局限也在这条链上：定时器不在窗口关闭时显式停止（靠 daemon 随进程退出），state 单向——详见"局限与批判"。


## 八、局限与批判

- `usePythonApi` 未处理 `pywebviewready`，若在桥注入前调用会抛错——生产项目应比照 `usePythonState` 加上就绪判断。
- `webview.SAVE_DIALOG` 是旧别名；上游 6.x 推荐 `webview.FileDialog.SAVE`（见 [04 原生交互](../../references/04-native-interaction.md) 的签名订正）。
- 仅演示 state 单向推送（Python→JS），没有演示 js_api 返回值回填（JS→Python 结果）——完整双向模式见 [WatermarkRemover-AI](02-watermark-remover-ai.md)。
- `get_entrypoint` 只覆盖 py2app/Mac 布局，PyInstaller 的 `sys._MEIPASS` 布局需自行扩展（对照 [KLinePlayground](05-kline-playground.md) 的 `get_resource_path`）。

## 九、关键文件索引

| 文件 | 职责 |
|---|---|
| `src/index.py` | 全部 Python 逻辑：Api / get_entrypoint / set_interval / create_window / start |
| `src/hooks/pythonBridge.js` | usePythonState（state 订阅）、usePythonApi（api 调用）两个 Hook |
| `src/index.jsx` | React 组件，消费上述 Hook |
| `vite.config.js` | 前端构建配置（构建产物落到 gui/ 供 Python 加载） |
| `build-windows.spec` / `build-linux.spec` | 跨平台 PyInstaller 打包 |
