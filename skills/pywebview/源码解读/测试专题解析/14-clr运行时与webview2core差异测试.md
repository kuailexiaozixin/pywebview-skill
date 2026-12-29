# 测试专题解析 · 14 clr运行时与webview2core差异测试

## 1. 涉及测试文件

| 测试文件 | 行数 | 核心验证点 |
|---|---|---|
| `tests/test_clr_runtime.py` | 345 | `select_runtime` 逻辑（coreclr → netfx → mono），`PYTHONNET_RUNTIME` 与 `PYTHONNET_CORECLR_RUNTIME_CONFIG` 环境变量、显式运行时选择、平台默认、核心 CLR 与 .NET Framework 的运行时差异、平台默认（win32 → netfx，darwin → mono）、x64 与 arm64 的 CLR 配置、核心 CLR 与 Windows Desktop App 的 `runtimeOptions` 结构、x64 与 x64 相关的 `DLL` 路径、非 x64 Python 不使用 x64 dotnet root、显式 `DOTNET_ROOT` 与 `DOTNET_ROOT_X64` 的优先级、核心 CLR 运行时配置文件（`runtimeOptions`） |

| `tests/test_webview2core_header_diff.py` | 74 | WebView2Core 请求头 diff（`_diff` / `compute_request_header_diff`）：增/删/改与大小写不敏感（`User-Agent` 与 `user-agent` 视为同一头） |
> 对应源码位置：`pywebview/webview/util.py`（`select_runtime`），`pywebview/webview/platforms/winforms.py`（`CoreWebView2EnvironmentOptions`、`EnsureCoreWebView2Async`），`pywebview/webview/platforms/webview2core.py`（`compute_request_header_diff`）。

---

## 2. `test_clr_runtime.py` 核心逻辑

### 2.1 `select_runtime` 逻辑

- **默认行为**：若未配置 `PYTHONNET_RUNTIME`，则根据 `sys.platform` 选择默认运行时：`win32` → `netfx`（.NET Framework），`darwin` → `mono`。
- **显式选择**：`PYTHONNET_RUNTIME` 环境变量可强制 `coreclr`、`netfx`、`mono`。
- **核心 CLR 优先**：若 `coreclr` 可用（Python 使用 `pythonnet` 且 `coreclr` 可加载），则优先选择 `coreclr`，否则降级到 `netfx` 或 `mono`。
- **显式覆盖**：`PYTHONNET_CORECLR_RUNTIME_CONFIG` 可覆盖默认运行时配置，但 `select_runtime` 仍需确定基础运行时（`coreclr`、`netfx`、`mono`）。

### 2.2 `TestSelectRuntime` 核心断言

| 测试 | 验证点 |
|---|---|
| `test_prefers_coreclr` | `select_runtime` 优先返回 `coreclr`，`load.attempts == ['coreclr']`，环境变量 `PYTHONNET_RUNTIME` 设为 `coreclr` |
| `test_falls_back_to_netfx_when_coreclr_is_unavailable` | `load` 尝试 `coreclr` 失败后降级到 `netfx`，`attempts == ['coreclr', 'netfx']`，环境变量 `PYTHONNET_RUNTIME` 设为 `netfx` |
| `test_does_not_fall_back_on_keyboard_interrupt` | `KeyboardInterrupt` 被捕获，`attempts == ['coreclr']`，未触发 `netfx` 降级 |
| `test_explicit_runtime_choice_is_honoured` | `PYTHONNET_RUNTIME` 显式设置为 `netfx`（`monkeypatch.setenv`）后 `select_runtime` 返回 `netfx`，`load.attempts == ['netfx']` |

### 2.3 `TestRuntimeConfig` 核心验证点

| 测试 | 验证点 |
|---|---|
| `test_coreclr_attempt_points_at_a_windowsdesktop_config` | `select_runtime` 使用 `coreclr` 时，`PYTHONNET_CORECLR_RUNTIME_CONFIG` 环境变量指向有效的 JSON 配置文件；`runtimeOptions.framework.name == 'Microsoft.WindowsDesktop.App'`；`framework.version == '6.0.0'`；`runtimeOptions.tfm == 'net6.0-windows'`；`runtimeOptions.rollForward == 'LatestMajor'` |
| `test_an_existing_config_is_left_alone` | `monkeypatch.setenv('PYTHONNET_CORECLR_RUNTIME_CONFIG', '/app/theirs.json')` 后 `select_runtime` 不覆盖该路径，`os.environ['PYTHONNET_CORECLR_RUNTIME_CONFIG']` 保持不变 |
| `test_coreclr_attempt_prefers_x64_dotnet_root_for_x64_python` | `monkeypatch.setattr(sysconfig, 'get_platform', lambda: 'win-amd64')`，`monkeypatch.setattr(sys, 'platform', 'win32')`，`monkeypatch.setenv('ProgramFiles', r'Program Files')`，`select_runtime` 使用 `x64_root = os.path.join(r'Program Files', 'dotnet', 'x64')`；`DOTNET_ROOT` 与 `DOTNET_ROOT_X64` 均等于 `x64_root` |
| `test_an_existing_dotnet_root_is_left_alone` | `monkeypatch.setenv('DOTNET_ROOT', r'custom-dotnet')`，`monkeypatch.setenv('DOTNET_ROOT_X64', r'custom-dotnet-x64')`，`select_runtime` 保留这两个变量值 |

### 2.4 `TestInteropDllPath` 核心验证点

| 测试 | 验证点 |
|---|---|
| `test_netfx_uses_framework_assemblies` | `PYTHONNET_RUNTIME=netfx` 时，`interop_dll_path` 返回 `webview/lib/net462/Microsoft.Web.WebView2.Core.dll` 和 `Microsoft.Web.WebView2.WinForms.dll`，且这些文件确实存在于 `net462` 子目录 |
| `test_coreclr_reuses_flat_lib_assemblies` | `PYTHONNET_RUNTIME=coreclr` 时，`interop_dll_path` 返回 `webview/lib` 目录下的扁平化路径，且该路径下的 `Microsoft.Web.WebView2.Core.dll` 与 `Microsoft.Web.WebView2.WinForms.dll` 确实存在 |

---

## 3. `test_webview2core_header_diff.py`

### 3.1 `TestComputeRequestHeaderDiff`

| 测试 | 验证点 |
|---|---|
| `test_no_change_returns_none` | 当请求头无变化时，`_diff` 返回 `None` |
| `test_adding_a_header` | `handler` 为 `request.headers['X-Extra'] = 'added'`，`extra = {'X-Extra': 'added'}`，`missing = set()` |
| `test_removing_a_header` | `handler` 为 `del request.headers['Accept']`，`extra = set()`，`missing = {'Accept'}` |
| `test_changing_a_headers_value` | `handler` 为 `request.headers['User-Agent'] = 'custom-agent'`，`extra = {'User-Agent': 'custom-agent'}`，`missing = set()` |
| `test_casing_only_rename_is_not_treated_as_add_and_remove` | `handler` 为 `request.headers.pop('User-Agent')` 后 `request.headers['user-agent'] = value`，`extra = {'user-agent': 'test-value'}`，`missing = set()`（`User-Agent` 与 `user-agent` 视为同一头） |

**核心验证点**：WebView2Core 的 `compute_request_header_diff` 仅比较 **键值对** 的 **增删改**，不考虑键名的大小写差异（`User-Agent` 与 `user-agent` 视为同一头）。

---

## 4. 依赖关系图

```
pywebview/util.py  select_runtime()  ←→  runtimeOptions (runtimeOptions.framework)  ←→  runtimeOptions.framework.name / version / tfm / rollForward
        │
        └─> 核心 CLR (coreclr)  ←→  System.Private.CoreLib (coreclr)
        └─>  .NET Framework (netfx)  ←→  mscorlib
        └─>  Mono (mono)  ←→  独立运行时
```

---

## 5. 排错锚点

| 现象 | 排错方向 |
|---|---|
| `select_runtime` 返回 `netfx` 而非 `coreclr` | 检查 `coreclr` 是否可加载（`pythonnet` 是否能 import `System`），`PYTHONNET_RUNTIME` 是否覆盖默认 |
| `coreclr` 运行时配置未生效 | 检查 `PYTHONNET_CORECLR_RUNTIME_CONFIG` 是否指向有效 JSON，`runtimeOptions.framework.name` 是否匹配 `Microsoft.WindowsDesktop.App` |
| `test_coreclr_attempt_prefers_x64_dotnet_root_for_x64_python` 失败 | `sysconfig.get_platform` 返回 `win-amd64` 且 `sys.platform` 为 `win32` 时，`x64_root` 必须匹配 `Program Files\dotnet\x64` |
| `test_an_existing_dotnet_root_is_left_alone` 失败 | `monkeypatch.setenv('DOTNET_ROOT', r'custom-dotnet')` 后 `select_runtime` 不应覆盖该路径 |
| `test_unusable_coreclr_falls_back_to_a_working_netfx` 失败 | `no-such-dotnet` 目录不存在或 `dotnet` 可执行文件缺失 |

---

## 6. 相关专题引用

- [05-evaluate_js与run_js测试.md](05-evaluate_js与run_js测试.md)
- [06-state共享状态测试.md](06-state共享状态测试.md)
- [07-dom操作测试.md](07-dom操作测试.md)
- [08-窗口几何与形态测试.md](08-窗口几何与形态测试.md)
- [09-视觉形态与透明测试.md](09-视觉形态与透明测试.md)