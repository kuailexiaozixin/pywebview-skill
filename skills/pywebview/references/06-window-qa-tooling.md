# 06 原生窗口质检工具

> 上游文档无窗口质检内容（只有调试模式与 DevTools 说明，见 [pywebview 官方调试文档](../pywebview/docs/guide/debugging.md) 与 [WebView2 官方性能文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/performance.md) 的 profiling 工具）；本文件全为本技能实证。配套脚本：`scripts/ui_window_verify.py`、`scripts/ui_automate.py`、`scripts/pywebview_capability_probe.py`、`scripts/run_ui_verify.bat`。
> 本地实证时点：pywebview 6.2.1；质检脚本已对标准库 HTTP 页面跑通 `--no-shot` 模式（退出码 0）。

## 导入与启动陷阱

- 库导入名是 `webview`（不是 `pywebview`）：`import webview`。
- `webview.start(func, args)` 的 `args` 必须是**可迭代对象（元组）**：正确写法 `webview.start(run_checks, (window, args))`。写成 `webview.start(run_checks, window, args)` 时第三个位置参数被误绑到 `localization` 形参，启动期报错、非运行期静默失败——以实测报错为准，不要按旧表述理解为「静默吞掉」。

## 像素截图边界

- **像素截图是可选增强，必须依赖真实显示器**：WebView2 的 `CoreWebView2` 只能在 UI 线程访问（须用 `form.Invoke` 调度），`CapturePreviewAsync` 需要窗口有真实渲染表面；隐藏窗口 / 无显示器的 headless 环境会截出 0 字节。截图前须先 `Show` 窗口；无显示器时自动降级为 DOM 法判空白，不影响主体检查。图像格式须用 `CoreWebView2CapturePreviewImageFormat.Png`（不是 `System.Drawing.Imaging.ImageFormat`）。
- **冻结壳的像素验证要先等 WebView2 首帧，再截图**：窗口 `Show` 后 WebView2 冷启动有一帧渲染延迟（实测：窗口刚 visible 时截到的是 ~92 字节的空白首帧，等 ~6s 才截到完整的 1280×815 实际页面 ~30KB）。截图时机太早会把「还在首绘」误判成「壳没开/白屏缺陷」。正确做法：截前等到 `window.events.loaded`（`Event.wait(timeout)`，6.2.1 实测 API；或固定看门狗 `time.sleep(~5)` 兜底），再 `Show` 后取 `CapturePreviewAsync`；空白/半帧属正常冷启动态，**不算缺陷**，须以「等 loaded 后仍全白」才判真白屏。DOM 法同理——首绘完成前 `evaluate_js` 取到的 DOM 可能为空，断言前先等 `loaded`。

  `events.loaded` 用法示例（与 `scripts/ui_window_verify.py` 的 `run_checks` 一致，实测 6.2.1）：

  ```python
  import threading, time

  def wait_first_paint(window, timeout: float = 25.0) -> bool:
      """等 WebView2 首帧渲染完成（loaded 事件），再放行截图/DOM 断言。
      在 pywebview 工作线程里调用（webview.start(func, args) 传进来的那个）。"""
      loaded = threading.Event()
      window.events.loaded += lambda: loaded.set()      # __iadd__ 订阅，window.py
      return loaded.wait(timeout)                       # 等价于 window.events.loaded.wait(timeout)

  # 用法：run_checks(window, args) 内
  if not wait_first_paint(window, timeout=25):
      issues.append("窗口加载超时（25s 内未收到 loaded 事件）")
      return
  time.sleep(args.wait)            # loaded 后再留一拍（页面内 JS/htmx 异步渲染）
  # …然后才是 DOM 断言 / CapturePreviewAsync 截图
  ```

  要点：`window.events.loaded` 是 `Event` 实例，`+=` 是订阅回调（`__iadd__`），`wait(timeout)`/`is_set()` 可直接调；回调在独立线程触发（`event.py` 里 `Event.set()` 起线程执行回调），所以主工作线程用 `threading.Event` 转一手再 `wait` 最稳。无头环境拿不到 `loaded` 时降级 DOM 法，别硬等。
- 需在**有窗口会话**运行（本地 Windows 桌面天然满足）；纯无界面 CI 应改用 headless 审计。无头截图可用 html2canvas（`evaluate_js` 注入页面内渲染 canvas 导出 PNG）——库以 `scripts/html2canvas.min.js` 随技能离线分发（官方 1.4.1、MIT），`ui_window_verify.py` 的 `_html2canvas_lib()` 读取它；pywebview 的 `evaluate_js` 不等 Promise，脚本用全局变量 `window.__h2c` 承接 `toDataURL` 结果再轮询。若该 js 缺失，无头截图回退会失败（仅降级 DOM 法判空白，不影响主体检查）。

## 四个 UI 工具的分工与边界（防误用）

| 工具 | 是否启动渲染 | 职责 | 何时用 |
|---|---|---|---|
| `ui_window_verify.py` | 是（pywebview 原生窗口） | 渲染后机器质检：DOM 断言 + 可选截图 | 有窗口会话，界面交付的默认机器手段；`--no-shot` 为无头冒烟 |
| `ui_automate.py` | 是（pywebview 原生窗口） | 交互自动化：点击/输入/导航/断言 | 有窗口会话，验证按钮/表单/状态切换 |
| `pywebview_capability_probe.py` | 是（pywebview 原生窗口） | 能力探针：窗口/DOM/桥/几何/版本的升级回归断言 | 升级后复核基线，定性版本相关坑 |

**能力边界**：窗口质检只对「已渲染的真实窗口」成立——`--no-shot` 无头模式能验 DOM 与几何、但验不了视觉；运行时由 JS 动态写入的样式/交互须在有窗口会话下验。重叠检测、对比度、容器溢出三项在 `ui_window_verify.py` 内做渲染后断言（判据本身属 Web 页面通用规则）。

## 能力探针（升级回归）

`scripts/pywebview_capability_probe.py`：仅依赖 `webview`（测试页用标准库 `http.server`），真实开窗验证 DOM API、drag-region、`load_css`、`window.state` 双向同步与变更订阅，并新增回调内求值计时、HWND/DPI、min_size 与 Region 读回断言；退出码 0 当且仅当全过。用于升级 pywebview 或更换运行环境后的能力核验，不是日常交付必跑门禁。

- **坑（实测 6.2.1）**：脚本用 `webview.start(private_mode=True)`，pywebview 会在**当前工作目录**误建字面量目录 `%SystemDrive%/ProgramData/Microsoft/Windows/Caches`（环境变量未展开，库行为非本脚本 bug；直接 `start(private_mode=True)` 即可复现）。脚本已内置 `_cleanup_private_mode_dir()` 在结束时删除该空目录树——仅当整棵树无任何文件时才删，避免误删用户数据。自写脚本若也用 `private_mode=True`，应同样在运行后清理，或改用非 private 模式。
- **静默宿主与退出的实测边界（6.2.1 + WebView2）**：① 两个进程共用同一 WebView2 用户数据目录（如同一 `LOCALAPPDATA` 下的 `.../webview2`）时，`CreateCoreWebView2ControllerAsync` 报 `0x8007139F`；本机在复用默认数据目录的条件下试过 `minimized=True` 与 `hidden=True` 均复现该错，改用独立数据目录后 `hidden=True` 正常——故遇 `0x8007139F` 应**优先排查数据目录锁**，不可直接归因于 `minimized` 参数；② `private_mode=True` 在本机关闭窗口时曾弹出 .NET `PythonException: 1`（批量删除用户数据目录失败），改用 `private_mode=False` 后消失，需干净退出时可据此切换。
