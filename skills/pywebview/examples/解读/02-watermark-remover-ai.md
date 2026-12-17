# WatermarkRemover-AI 深度解读

> 这是**单窗口完整生命周期**的范本：从"隐藏起窗 → 模型异步准备 → 用户配置 → 起 AI 子进程 → 流式回传进度/日志 → 可取消 → 关窗清理"走完一条真实桌面应用的全链路。它把 pywebview 当作 AI 命令行工具的 GUI 外壳，重点在**长任务管理和前端状态推送**。
> 项目本体：[../WatermarkRemover-AI/](../WatermarkRemover-AI/)　|　项目 README：[../WatermarkRemover-AI/README.md](../WatermarkRemover-AI/README.md)
> 上游：[`D-Ogi/WatermarkRemover-AI`](https://github.com/D-Ogi/WatermarkRemover-AI) @ `127108a`（上游完整快照）

## 一、它解决什么问题

一个 AI 去水印程序的核心逻辑是命令行（`remwm.py`），但要给用户图形界面：选文件、调参数、看实时进度、中途取消。难点有三：① AI 模型准备耗时，不能卡住 UI；② 处理过程要实时把进度/日志推给前端；③ 进程要能被干净取消、关窗时不留子进程。这个示例用 `Api` 类 + daemon 线程 + CustomEvents 推送给出完整解法。

## 二、架构分层

```
remwmgui.py
├── Api（js_api 控制器，15 方法）
│   ├── 配置层：_load_config / save_config / get_config（YAML 持久化）
│   ├── 模型层：_models（ModelPreparation，异步下载/校验权重）
│   ├── 任务层：start_processing / _run_process / stop_processing（子进程 + 进度流）
│   ├── 安全层：_would_overwrite_input / _check_file_conflicts（防覆盖）
│   └── 推送层：_call_js（evaluate_js 包装，异常吞掉）
├── main()：configure_runtime → Api() → create_window(hidden) → start(startup)
└── desktop_runtime.py：APP_ROOT / data_dir / python_executable / worker_options（冻结态路径适配）
ui/index.html（45 处 pywebview 引用）
└── pywebviewready + setInterval 轮询 → pywebview.api.* → CustomEvent 监听
```

## 三、核心机制链一：起窗到就绪

1. **运行时配置**（`main()` 首行 `configure_runtime()`）：设置冻结态（PyInstaller）的路径、编码、环境变量，保证后续 `APP_ROOT`/`python_executable` 在打包后仍指向正确位置。
2. **Api 构造即启动模型准备**：`Api.__init__` 里 `self._models = ModelPreparation(); self._models.start(check=True)`——`check=True` 表示只校验不下载，避免起窗就拉大模型。模型状态机（ready/downloading/error）由 `get_model_status()` 暴露给前端。
3. **隐藏起窗**：`create_window(..., hidden=hidden, min_size=(800,600), background_color='#050505')`。`hidden=True` 让窗口先不显示，配合 `start(startup, args=(window, api))` 在启动钩子里做初始化，等准备完再显示，避免白屏/空壳。
4. **关闭即清理**：`window.events.closed += api._close`——`_close` 置 `_closed=True`、调 `stop_processing()` 杀子进程、`_models.close()` 释放模型资源。对应 [01 窗口与生命周期](../../references/01-window-and-lifecycle.md) 的事件纪律。

## 四、核心机制链二：一次处理任务的完整流转

这条链是本例精华——展示"如何在 GUI 里安全跑一个长任务并实时反馈"：

1. **前端提交**（JS）：`await pywebview.api.startProcessing(settings)`，settings 是包含 input/output/overwrite/各种参数的字典。
2. **前置校验**（Python `start_processing`）：依次检查 `is_running`（防重入）、模型是否 ready、input 是否为空、`_would_overwrite_input`（**安全护栏**：禁止输出覆盖输入）、`_check_file_conflicts`（未开 overwrite 时列出已存在输出）。任一失败返回 `{'error': ...}` 而非抛异常——**用返回值传递业务错误**，前端统一处理。
3. **配置落盘**：`save_config(...)` 把本次参数写进 YAML，下次启动复用。
4. **拼命令行**：`cmd = [python_executable(), str(APP_ROOT/'remwm.py'), input, output]`，再按需 append `--overwrite`/`--transparent`/`--max-bbox-percent=...` 等参数。`python_executable()` 保证冻结态用正确的解释器；`worker_options`（Windows 下 `CREATE_NO_WINDOW`）在 `_run_process` 里避免弹黑框。
5. **后台起任务**：`threading.Thread(target=self._run_process, args=(cmd,), daemon=True).start()`，立即返回 `{'status':'started'}` 给前端。整个任务在 daemon 线程跑，GUI 不阻塞。
6. **流式回推**（`_run_process`）：`subprocess.Popen` 起 CLI，逐行读 stdout：
   - 解析进度行（`int(progress_str.replace('%',''))`）→ `_call_js(f'updateProgress({progress})')`；
   - 普通日志用 `json.dumps(line)` 转义后 `addLog(escaped, color)`，并按内容着色（error/failed→红、warning→黄、success/done/saved→绿，其余灰）——**JSON 转义是关键**，防止日志里的引号/换行破坏 JS 代码；
   - 结束推 `processingComplete({success, cancelled, exit_code})`，成功判定综合退出码和 `_stop_requested`。
7. **异常兜底**：`except` 里把 traceback 也 `json.dumps` 后推给前端展示；`finally` 里关 stdout、置 `is_running=False`、清 process 引用。
8. **取消**（`stop_processing`）：置 `_stop_requested` Event，`process.terminate()` → `wait(timeout=0.5)` → 超时则 `kill()` → `wait(timeout=3)`。三级递进（温和终止→超时→强杀）兼顾响应速度和可靠性。

**链条结论**：`JS 提交 → 校验+落盘 → daemon 线程跑 CLI → 逐行 stdout 解析 → JSON 转义后 evaluate_js 推 CustomEvent → 前端更新`。这是 examples 示例集里"GUI 包裹 CLI"模式的教科书实现。

## 五、Python→JS 推送机制：`evaluate_js` 包装

`_call_js(js_code)` 是全例推送中枢：

```python
def _call_js(self, js_code):
    if self.window:
        try:
            self.window.evaluate_js(js_code)
        except Exception:
            pass
```

- **异常吞掉**：关窗过程中窗口可能已销毁，`evaluate_js` 抛错不能影响业务线程——这是与 [StellarHub 的 JsSender](04-stellarhub.md) 相比更朴素但有意的取舍。
- **CustomEvent 约定**：Python 推 `document.dispatchEvent(new CustomEvent('pywebview-progress', {detail: ...}))`，前端 `addEventListener` 接收。相比直接调全局函数（`updateProgress()`），CustomEvent 是松耦合的事件总线，前端可多处监听。

## 六、设计思想与原则

1. **GUI 是 CLI 的壳**：核心算法留在独立脚本 `remwm.py`，GUI 只负责编排——职责清晰，CLI 可单独测试/复用。
2. **错误用返回值不用异常**：业务错误（覆盖、冲突、未就绪）返回 `{'error': msg}`，前端统一展示，避免异常跨桥传播的不确定性。
3. **状态机 + 锁 + Event**：`is_running`（布尔锁内保护）、`_process_lock`（互斥）、`_stop_requested`（取消信号）、`_closed`（关窗标志）——四个状态原语精确协同，防重入、防关窗竞态。
4. **模型准备与业务解耦**：`ModelPreparation` 独立管理权重的下载/校验/状态，UI 只查 `get_model_status()`。
5. **安全护栏前置**：覆盖输入检查、文件冲突检查都在起任务前完成，不给用户"跑完才发现覆盖"的体验。

## 七、pywebview API 精解

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(..., hidden=True, min_size=, background_color=)` | 隐藏起窗 | 配合 startup 钩子做延迟显示，避免空窗 |
| `webview.start(startup, args=(window, api), http_server=True, gui=...)` | 带钩子启动 | `gui="qt" if win32 else None`：Windows 用 qt，其它走默认链 |
| `window.events.closed += api._close` | 关窗清理 | `closed` 在窗口销毁后触发，适合资源回收 |
| `window.evaluate_js(js)` | 单向推送 | 包一层 `try/except` 吞掉关窗期异常 |
| `window.create_file_dialog(webview.FileDialog.OPEN/FOLDER, file_types=...)` | 选文件/目录 | 见 `browse_file`/`browse_folder`；取消返回 None |
| `js_api=api`（15 方法） | 双向桥 | 单一 Api 实例，符合单一 Controller 原则 |

## 八、可借鉴实践

- "长任务 + 实时进度"三件套：`daemon 线程 + subprocess.Popen + 逐行 stdout 推送`，配 `_stop_requested` Event 做取消。
- 所有推给 `evaluate_js` 的动态字符串都经 `json.dumps` 转义，杜绝注入和语法破坏。
- 业务错误用 `{'error': msg}` 返回，前端 `if (r.error) showError(r.error)`，跨桥边界清晰。
- WebView2 运行时检测脚本 `scripts/check_webview.py` 是最小化桥接验证的独立探针，值得复制到其它项目做起窗前自检。

## 源码级机制链：从"开始处理"到取消的完整路径

沿 `remwmgui.py` 的真实行号串起"JS 调 start_processing → 后台 AI 子进程 → 流式推送 → 取消"：

1. **三件套状态初始化**（`remwmgui.py:34-42`）：`Api.__init__` 建立 `self._process_lock = threading.Lock()` 与 `self._stop_requested = threading.Event()`——前者保护进程句柄的互斥访问，后者承载跨线程的取消信号。

2. **启动前临界区**（`remwmgui.py:327-334`）：`start_processing()` 在 `with self._process_lock:` 内先清 `self._stop_requested.clear()`（清除上次残留取消信号），再 `threading.Thread(target=self._run_process, args=(cmd,), daemon=True).start()`——**锁内只做"清信号 + 起线程"，不做耗时工作**，避免卡住 GUI。

3. **后台轮询取消**（`remwmgui.py:337-369`）：`_run_process` 在子进程存活期间周期性 `with self._process_lock:` 检查 `if self._stop_requested.is_set():` 决定是否 terminate；锁保护的是"读取消标志 + 操作进程句柄"这一组动作的一致性。

4. **JS 取消入口**（`remwmgui.py:426-428`）：`stop_processing()` 只做 `self._stop_requested.set()`——不直接碰进程，把终止动作交给后台线程的检查点。这是"发信号而非跨线程强杀"的安全模式。

5. **结果回推**（`remwmgui.py:400, 418-422`）：`_call_js(js_code)` 内 `self.window.evaluate_js(js_code)` 把 `processingComplete({...})` 推给前端；`cancelled` 字段由 `_stop_requested.is_set()` 生成。

**链条结论**：`JS start → 锁内起线程 → 后台检查 Event → JS stop 置位 → 检查点终止 → evaluate_js 回推`。推送失败被 `_call_js` 静默吞掉（无日志）——这一缺陷见"局限与批判"。


## 九、局限与批判

- `_call_js` 吞掉所有异常，推送失败无任何日志——调试期难以发现"前端没收到事件"。可加 `logger.debug` 而不是完全静默。
- 高频逐行推日志没有节流/批量，AI 输出密集时 `evaluate_js` 调用可能堆积——[StellarHub](04-stellarhub.md) 的 `JsSender` 有界队列正是为此而生。
- `gui="qt"` 在 Windows 强制 Qt 后端（需 `pywebview[qt]` 依赖），与技能推荐的"Windows 默认 WebView2"路线不同；这是上游项目历史选择，复刻时需权衡依赖体积。
- `webview.start(startup, ...)` 里 `startup` 钩子若抛异常，窗口可能停在 hidden 状态——生产代码应在钩子里做 `try/finally` 保证显示。

## 十、关键文件索引

| 文件 | 职责 |
|---|---|
| `remwmgui.py` | Api 类（配置/模型/任务/推送）、main 起窗、`_run_process` 子进程流 |
| `ui/index.html` | 前端：pywebviewready 桥接、CustomEvent 监听、进度/日志渲染 |
| `desktop_runtime.py` | 冻结态路径、data_dir、python_executable、worker_options |
| `desktop_models.py` | ModelPreparation 模型准备状态机 |
| `scripts/check_webview.py` | 最小化桥接验证探针 |
| `requirements.txt` | 按平台条件依赖（`[qt]`/Web extras） |
