# AutoRewarder 深度解读

> 这是**多窗口协作 + 关闭到托盘 + 双入口（GUI/headless）**的范本。它示范了 pywebview 应用里两个高频难题的正解：如何让多个窗口共享一个 js_api、如何在关窗时干净回收所有窗口、如何把 GUI 逻辑与命令行定时任务共用一套后端。
> 项目本体：[../AutoRewarder/](../AutoRewarder/)　|　项目 README：[../AutoRewarder/README.md](../AutoRewarder/README.md)
> 上游：[`safarsin/AutoRewarder`](https://github.com/safarsin/AutoRewarder) @ `ffbe0fe`（上游完整快照）

## 一、它解决什么问题

AutoRewarder 是一个自动任务工具，既是 GUI 应用（4 个窗口：主窗 + History + BackgroundLogs + Statistics），又能被系统开机自启以 `--headless` 命令行模式跑定时任务。它要证明：① 多窗口共享一个 `Api` 实例如何组织；② 主窗关闭时其它窗口不能残留（pywebview 只要有任一窗口开着进程就不退出）；③ "关闭到托盘"与"真正退出"两条路径如何区分；④ GUI 与 headless 如何共用后端且互不拖累启动速度。

## 二、架构分层

```
AutoRewarder.py（入口，先解析 --headless）
├── --headless → AutoRewarder_CLI.main()（不走 GUI，不 import webview）
└── GUI 路径（懒加载 webview + src.api）
    ├── api = AutoRewarderAPI()（40+ 方法，src/api.py）
    ├── window = create_window(..., js_api=api)  ×4 共享同一 api
    ├── api.set_window(window)         把主窗引用注入 api（供日志推送）
    ├── events.closed += _destroy_secondary_windows
    ├── _install_tray(app_window)      pystray + closing 钩子
    └── start(icon=..., gui="qt")
src/api.py        — Api 类：窗口管理 / 搜索执行 / 设置 / 统计
src/config.py     — 配置持久化 + GUI_DIR/ASSETS_DIR 路径
AutoRewarder_CLI.py — headless 定时执行器（复用后端）
```

## 三、核心机制链一：双入口与懒加载

`AutoRewarder.py` 的 `__main__` 第一件事是 `argparse` 解析 `--headless`（`add_help=False` + `parse_known_args`）：

```python
if args.headless:
    if "--headless" in sys.argv: sys.argv.remove("--headless")
    from AutoRewarder_CLI import main as headless_main
    headless_main()
    sys.exit(0)
```

关键设计：
- **`parse_known_args` 保留其余参数**：`--account`、`--pc` 等留给 CLI 自己的解析器消费，入口层只吃掉 `--headless`。
- **先删 `--headless` 再转交**：避免 CLI 解析器因不认识该参数而报错。
- **webview 懒加载**：`import webview` 和 `from src.api import ...` 都放在 headless 分支**之后**——注释明确写"so the headless path doesn't pay for the pywebview import cost"。定时任务是后台高频触发的，省掉 GUI 库导入开销有实际意义。这是 [SKILL.md 阶段 1](../../SKILL.md) "定后端"与"优雅降级/Headless 路径"原则的具体落地。

## 四、核心机制链二：多窗口共享 Api 与生命周期回收

1. **共享 api**：4 个窗口都用 `js_api=api`（同一个 `AutoRewarderAPI` 实例）。这靠 `api.set_window(window)` 让 api 持有**主窗**引用用于日志推送（`evaluate_js` 推到主窗），而子窗只需能调 api 方法即可。
2. **窗口复用而非重建**（`src/api.py` 的 `_reuse_window`）：打开 History/Statistics 前先检查目标窗口是否已在 `webview.windows` 列表里；若在，则 `load_url` + `show()` 唤醒旧窗，而不是 `create_window` 新建。这样避免重复窗口、保留滚动位置。
3. **关窗回收全部窗口**：`events.closed += _destroy_secondary_windows` 遍历 `list(webview.windows)`，`other.destroy()` 掉除主窗外的所有窗口。注释点明了**为什么用 `closed` 而非 `closing`**：`closed` 只在真正关闭时触发（托盘 hide 路径从 `closing` 返回、不会走到 `closed`），是正确的回收时机；且必须 `list(...)` 拷贝后遍历，避免边遍历边销毁导致列表变化。
4. **异常不中断回收**：`except Exception` 里只 `print` 不 re-raise——否则一个窗口销毁失败会中止整个 teardown，留下其它窗口。注释解释"主窗正在销毁，`evaluate_js` 日志不可靠，所以打 stdout"。

**链条结论**：`一 Api 多窗口 → 复用 load_url/show 而非重建 → closed 事件统一 destroy 子窗 → 单窗异常不阻断整体回收`。这套模式是所有"多窗口 pywebview 应用"的参考实现。

## 五、核心机制链三：关闭到托盘的双路径

`_install_tray(app_window)` 是托盘逻辑核心，用了一个精巧的**可变容器绕过闭包限制**：

```python
close_to_tray = api.get_close_to_tray()   # 启动时读一次配置
allow_exit = {"value": False}             # 用 dict 而非 bool

def on_closing():
    if allow_exit["value"]: return True    # 真退出：允许关闭
    try: app_window.hide()
    except Exception: pass
    return False                           # hide 到托盘：取消关闭

def on_exit(icon, item):
    allow_exit["value"] = True             # 托盘 Exit：打开真退出开关
    icon.stop()
    app_window.destroy()
```

要点：
- **`events.closing += on_closing` 返回 `False` 取消关闭**——这是 pywebview "关窗拦截"的标准语义（返回 False 阻止窗口销毁）。
- **`allow_exit` 用 `{"value": False}` 而非裸布尔**：因为 `on_closing` 是闭包，若用 `allow_exit = False` 再在 `on_exit` 里 `allow_exit = True`，Python 会把它当局部变量赋值、不改外层；用可变 dict 改 `["value"]` 则两侧共享。这是 Python 闭包的经典陷阱，示例处理得很干净。
- **配置启动时读一次**：`close_to_tray` 在 startup 读取，注释说明"设置里改开关下次启动生效"——与 hide_browser/autostart 的持久化策略一致，避免运行中切换导致的复杂状态。
- **pystray 图标逐帧/菜单**：`pystray.Menu(MenuItem("Open", on_show, default=True), MenuItem("Exit", on_exit))`，`MenuItem(default=True)` 表示双击托盘图标触发 Open。

## 六、设计思想与原则

1. **双入口共用后端**：GUI 和 headless 共享 `AutoRewarderAPI` 背后的业务逻辑，只在入口层分流——一份业务、两种呈现。
2. **懒加载重型依赖**：非 GUI 路径不 import webview，把导入成本从定时任务路径上摘掉。
3. **多窗口生命周期集中管理**：窗口创建、复用、回收都在入口层统一编排，业务 Api 不管窗口生死。
4. **状态用可变容器穿透闭包**：`allow_exit` dict 是跨回调共享状态的简洁手法。
5. **失败降级不中断**：托盘装不上（`import pystray` 失败）只打印警告，应用仍可用；子窗销毁失败不影响其它窗口回收。

## 七、pywebview API 精解

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(..., resizable=False, background_color=)` ×4 | 多窗口 | 共享同一 `js_api=api` 实例 |
| `api.set_window(window)` | 注入主窗引用 | 让 api 能 `evaluate_js` 推日志到主窗 |
| `webview.windows` | 全局窗口列表 | 复用检查 + `closed` 时统一 destroy |
| `window.load_url(url)` + `show()` | 窗口复用 | 已存在则唤醒，不新建 |
| `window.hide()` / `show()` | 托盘隐藏/恢复 | 配 `closing` 返回 False |
| `events.closing +=`（返回 False） | 拦截关闭 | 区分"隐藏到托盘"与"真退出" |
| `events.closed +=` | 真关闭后清理 | 回收所有子窗（不是 `closing`） |
| `evaluate_js("JSON.stringify({x: window.screenX,...})")` | 读 JS 侧几何 | 用于 dock 定位：从 JS 拿窗口坐标回 Python |
| `start(icon=..., gui="qt")` | 带托盘图标启动 | Windows 用 qt 后端 |

## 八、可借鉴实践

- 多窗口应用：所有窗口共享一个 Api 实例，用 `set_window` 指定"主窗"承载推送；`events.closed` 统一回收。
- "关闭到托盘"：用 `closing` 返回 False + 可变容器标志位区分 hide/exit，托盘 Exit 时先置标志再 destroy。
- GUI/CLI 双入口：入口层解析参数分流，重型 GUI 库放到 GUI 分支懒加载。
- 跨回调共享布尔状态用 `{"flag": bool}` 容器，绕开闭包赋值陷阱。

## 源码级机制链：GUI/headless 双入口与关窗到托盘

沿 `AutoRewarder.py` 的真实行号串起"入口分流 → 窗口创建 → 关窗拦截"：

1. **入口分流**（`AutoRewarder.py:25-43`）：`argparse` 解析 `--headless`（第 25 行定义）；若置位，第 32-38 行 `from AutoRewarder_CLI import main as headless_main` 后调用——**关键在 `import webview` 被推迟到第 43 行**，headless 路径根本不加载 GUI 库，启动成本为零。

```python
# AutoRewarder.py:32-43（真实摘录）
if args.headless:
    if "--headless" in sys.argv:
        sys.argv.remove("--headless")
    from AutoRewarder_CLI import main as headless_main
    headless_main()
# GUI path — import webview + the API lazily so the headless path doesn't
# ...
import webview
```

2. **窗口创建**（`AutoRewarder.py:49`）：GUI 路径才 `webview.create_window(...)`；第 60-64 行的注释说明二级窗口（History/Statistics）是独立 pywebview 窗口。

3. **关窗拦截**（`AutoRewarder.py:67-76, 88, 98-99`）：`allow_exit = {"value": False}`（第 88 行）是跨回调共享的可变容器；`on_closing()`（第 98 行）检查它——为 False 时不放行关闭、转为隐藏到托盘；托盘 `on_exit`（第 114 行）置 `allow_exit["value"] = True` 后真正退出。

4. **销毁钩子**（`AutoRewarder.py:66-76`）：`_destroy_secondary_windows` 绑在"真实关闭"事件上（注释明确托盘 hide 路径会 return 而不触发），遍历 `webview.windows` 回收二级窗——注意注释承认销毁过程中 `evaluate_js` 不可靠，故不调用。

**链条结论**：`argparse 分流 → 懒加载 webview → create_window → closing 拦截（dict 状态跨回调）→ 托盘 exit 放行 → 批量销毁子窗`。用 dict 而非 bool 是因为闭包内需要可变引用——这是"状态穿透闭包"的经典手法，详见"设计思想与原则"。


## 九、局限与批判

- 4 个窗口共享一个 Api，Api 达 40+ 方法，已成"上帝对象"——[StellarHub](04-stellarhub.md) 用 5 个 js_api 模块按窗口切分是更可扩展的做法。
- `gui="qt"` 强制 Qt 后端，需 `pywebview[qt]` 依赖，与默认 WebView2 路线不同。
- 窗口复用用 `webview.windows` 全局列表做"按类型查找"，但列表里没有窗口类型标签，实际是靠 url/标题匹配——窗口多时易脆弱。
- 托盘依赖 pystray + Pillow（额外依赖），对"零依赖托盘"有需求的场景可参考 [04 原生交互](../../references/04-native-interaction.md) 的 `Shell_NotifyIconW` 路径。

## 十、关键文件索引

| 文件 | 职责 |
|---|---|
| `AutoRewarder.py` | 双入口分流、GUI 起窗、多窗口生命周期、托盘逻辑 |
| `AutoRewarder_CLI.py` | headless 定时执行器 |
| `src/api.py` | AutoRewarderAPI（40+ 方法）：窗口管理/搜索/设置/统计 |
| `src/config.py` | 配置持久化 + 路径常量 |
| `gui/index.html` 等 | 4 个窗口各自的 UI |
| `AutoRewarder.spec` / `_Portable.spec` | 标准版/便携版打包 |
