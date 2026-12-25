# 04 原生交互：对话框、菜单、拖放、下载、Cookie、托盘

> 基础签名（`FileDialog`、`Menu`/`MenuAction`/`MenuSeparator`、`get_cookies`）以上游 [pywebview API 参考](../pywebview/docs/api/README.md) 为准；本文件只记上游未收录的勘误、语义细节与实现边界，均经 6.2.1 源码或内省核对。Cookie 等持久化数据所在的 WebView2 用户数据文件夹（位置、生命周期、卸载清理、多实例共享）见 [WebView2 官方 UDF 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md)。

## 对话框（含签名订正）

> **适用场景**：需要用户选择文件（打开/保存）、确认操作、输入文字。
> 桌面应用可用原生文件对话框补充 HTML 表单（是否使用取决于项目交互设计）。

```python
# 打开文件
file_path = window.create_file_dialog(
    dialog_type=webview.FileDialog.OPEN,      # FileDialog.OPEN / FileDialog.FOLDER / FileDialog.SAVE
    directory='',                           # 默认目录
    allow_multiple=True,                    # 多选
    file_types=('Excel文件 (*.xlsx;*.xls)', '所有文件 (*.*)')
)

# 保存文件
save_path = window.create_file_dialog(
    dialog_type=webview.FileDialog.SAVE,
    save_filename='output.xlsx'
)

# 确认对话框
result = window.create_confirmation_dialog('确认删除？', '此操作不可撤销')  # 签名 (title, message)，单参调用抛 TypeError
# 返回 True/False
```

---

## 文件拖放

比"点按钮 → `create_file_dialog`"更自然的桌面交互：把文件拖入窗口即可拿到**完整路径**，走 `window.dom` 的 `drop` 事件（pywebview 增强该事件以返回真实路径）：

```python
from webview.dom import DOMEventHandler

def on_drop(e):
    path = e['dataTransfer']['files'][0]['pywebviewFullPath']   # 拖入文件的完整路径
    print('dropped:', path)

window.dom.document.events.drop += DOMEventHandler(on_drop, prevent_default=True, stop_propagation=True)
```

> ⚠️ **字段名已修正**：pywebview 拖放事件用的是 `e['dataTransfer']['files'][0]['pywebviewFullPath']`，**不是** `domTransfer`（全库无 `domTransfer` 字段）。`DOMEventHandler` 用于声明 `prevent_default` / `stop_propagation`，是推荐绑定方式。
> 与 `create_file_dialog` 互补：前者适合"拖入即处理"，后者适合"显式选择 / 多文件 / 保存路径"。
> `drop` 依赖 `window.dom`，须在窗口 / DOM 就绪后绑定。完整实现即本节代码。

---

## 菜单

> **适用场景**：应用有结构化功能需要组织——文件（打开/保存/退出）、编辑（撤销/重做）、帮助（关于/检查更新）。
> 菜单是最符合 Windows 桌面用户习惯的功能入口方式。

```python
from webview.menu import Menu, MenuAction, MenuSeparator

menu = [
    Menu('文件', [
        MenuAction('打开', lambda: on_open()),
        MenuAction('保存', lambda: on_save()),
        MenuSeparator(),
        MenuAction('退出', lambda: window.destroy()),
    ]),
    Menu('帮助', [
        MenuAction('关于', lambda: on_about()),
    ])
]

window = webview.create_window('App', url, menu=menu)
```

> **子菜单（submenu）**：pywebview **没有** `MenuSubMenu` 类。子菜单通过「在 `Menu` 的 `items` 里再放一个 `Menu`」实现——`Menu` 的签名是 `Menu(title, items: list[Menu | MenuAction | MenuSeparator])`，`items` 本身可含 `Menu`。下方 `「文件 ▸ 最近打开」` 即一个二级子菜单：

```python
from webview.menu import Menu, MenuAction, MenuSeparator

menu = [
    Menu('文件', [
        MenuAction('打开', lambda: on_open()),
        MenuSeparator(),
        Menu('最近打开', [                        # ← 嵌套 Menu = 子菜单（无 MenuSubMenu 类）
            MenuAction('report.txt', lambda: None),
            MenuAction('notes.txt', lambda: None),
        ]),
        MenuSeparator(),
        MenuAction('退出', lambda: window.destroy()),
    ]),
    Menu('帮助', [
        MenuAction('关于', lambda: on_about()),
    ]),
]
window = webview.create_window('App', url, menu=menu)
```
```

> **`title='__app__'` 语义（macOS 应用菜单）**：当 `Menu` 的 `title` 为特殊值 `'__app__'` 时，在 **macOS** 上该菜单会显示为系统标准应用菜单（菜单栏第一项，标题为应用名，含 About / Quit 等系统项）；在 **Windows / Linux** 上该菜单被**静默忽略**（不显示）。典型用法：在菜单列表最前面放一个 `Menu('__app__', [...])` 以兼容 macOS 应用菜单规范，Windows/Linux 自动跳过：
> ```python
> menu = [
>     Menu('__app__', [                    # macOS 应用菜单；Windows/Linux 忽略
>         MenuAction('关于', lambda: on_about()),
>     ]),
>     Menu('文件', [
>         MenuAction('打开', lambda: on_open()),
>     ]),
> ]
> ```

---

## Cookie 管理

```python
# 获取所有 cookie（无参数；返回 list[Cookie]）
cookies = window.get_cookies()
# 清除全部 cookie（含 HttpOnly；无参数）
window.clear_cookies()
```

> ⚠️ **已修正**：`get_cookies()` **不接受任何参数**（签名 `(self)`）。pywebview 不提供"按 URL 过滤 cookie"的接口，调用 `get_cookies('http://...')` 会抛 `TypeError`。`clear_cookies()` 同样无参数（实证 6.2.1 两方法均为 `Window` 实例方法，真实存在）。

**浏览级数据清理 `clear_data()`**：6.x 官方提供 `webview.clear_data(data)`，按 `WebsiteData` 枚举位（`COOKIES`/`CACHE`/`STORAGE`/`ALL`，可 `|` 组合）清除，比逐窗 `clear_cookies()` 更彻底（连 HTTP 缓存、localStorage/IndexedDB 一起清）。**参数与枚举以 [pywebview 官方 API 参考](../pywebview/docs/api/README.md) 为准**；本机源码实证的硬约束：① 必须在 `webview.start()` 之后、有打开窗口时调用，否则抛 `WebViewException`；② 首屏未加载完成且在阻塞 handler 里调用会抛异常（图中等首屏就绪）；③ Windows 上各窗口共享网站数据，清一次影响所有窗口；④ Qt 后端忽略 `WebsiteData.STORAGE`（告警）。「退出即清数据」应在 `closing` 事件里调它，别在 `start()` 前。

---

## 文件下载

> ⚠️ **已修正**：pywebview **没有** `events.download` 事件（`window.events` 清单中无 `download`）。开启下载能力只需设置全局开关，由 WebView2 引擎原生处理保存对话框：

```python
# 启用下载（全局开关，应在 webview.start() 之前设置）
webview.settings['ALLOW_DOWNLOADS'] = True

# 触发下载：前端 JS 发起下载请求，或由后端返回带 Content-Disposition 的响应，
# WebView2 会弹出原生"另存为"对话框，无需额外事件监听。
```

> 如需自定义下载落盘路径，配合 `create_file_dialog(dialog_type=webview.FileDialog.SAVE, save_filename=...)` 让用户选择。

---

## 系统托盘：零依赖路径优先

> **适用场景**：常驻后台、快速唤醒（定时监控、消息提醒）；关闭窗口时收进托盘而非退出。
> pywebview 没有内置托盘（`webview.TrayIcon` 不存在、`create_window` 无 `tray` 参数），按下面顺序选路径：

1. **要零依赖 / 自绘图标动画 / 自绘菜单** → 走 `ctypes + Shell_NotifyIconW`（路径 A）。
2. **可接受第三方依赖** → `pystray` + `Pillow`，跑在 **daemon 线程**（路径 B），不要起子进程。

> ⚠️ **禁令（6.2.1 实测 + 官方定性）**：不要把 `Window` 传进 `multiprocessing.Process`。`pickle.dumps(window)` 抛 `TypeError: cannot pickle '_thread.lock' object`，Windows `spawn` 起不来；片段若再缺 `if __name__ == '__main__':` 守卫，还会复刻进程。`pystray.Icon.run()` 自带消息循环，**线程就够**，无需进程隔离。
> **官方权威佐证（issue #1384）**：维护者明确「Window 对象因 threading events 无法序列化（cannot be serialised），这是 show stopper」。这解释了 `pickle` 报错的根因——不是配置问题，是设计上就不可跨进程传。需要非阻塞多进程架构时，参考官方 6.2 起随附的 `multiprocess` 示例（独立进程 + 消息代理），**进程间只传可序列化数据，不传 Window**。

### 路径 A：ctypes + `Shell_NotifyIconW`（零依赖）

```python
import ctypes
import ctypes.wintypes as wt

class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('hWnd', wt.HWND), ('uID', wt.UINT),
                ('uFlags', wt.UINT), ('uCallbackMessage', wt.UINT), ('hIcon', wt.HICON),
                ('szTip', wt.WCHAR * 128), ('dwState', wt.DWORD),
                ('dwStateMask', wt.DWORD), ('szInfo', wt.WCHAR * 256),
                ('uTimeoutOrVersion', wt.UINT), ('szInfoTitle', wt.WCHAR * 64),
                ('dwInfoFlags', wt.DWORD), ('guidItem', ctypes.c_byte * 16),
                ('hBalloonIcon', wt.HICON)]

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4

nid = NOTIFYICONDATAW()
nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
nid.hWnd = ctypes.c_void_p(hwnd).value   # hwnd 来自 window.native.Handle.ToInt32()
nid.uID = 77
nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
nid.uCallbackMessage = 0x0800             # 自定义 WM_TRAYICON
nid.hIcon = ctypes.windll.user32.LoadIconW(None, 32512)  # IDI_APPLICATION：系统共享图标，勿 DeleteObject
nid.szTip = '我的应用'
shell = ctypes.windll.shell32
shell.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell.Shell_NotifyIconW.restype = wt.BOOL
shell.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
# 启动转圈/状态更新：改 HICON 或 szTip 后 NIM_MODIFY；退出前 NIM_DELETE
```

1. `hwnd` 只在 `before_show` 之后可取（见 [01 窗口与生命周期](01-window-and-lifecycle.md) 的原生句柄节）。
2. 托盘回调消息要真正响应点击，需自行处理 `WM_TRAYICON`（pywebview 不代管该消息）。
3. 退出前必须 `NIM_DELETE`，否则图标残留到下次登录。

### 路径 B：`pystray` daemon 线程

```python
import threading
import pystray
from PIL import Image

_tray = None

def on_exit(window):
    window.destroy()
    if _tray:
        _tray.stop()

def start_tray(window):
    global _tray
    _tray = pystray.Icon(
        'myapp', Image.open('app.ico'), '我的应用',
        pystray.Menu(
            pystray.MenuItem('显示', window.show),          # Window 方法可直接调
            pystray.MenuItem('退出', lambda: on_exit(window)),
        ),
    )
    threading.Thread(target=_tray.run, daemon=True).start() # 线程即可；绝不用 Process 传 window
```

1. 依赖：`pip install pystray Pillow`。
2. `icon.stop()` 后 `join()` 确认线程退出；`closing` handler 里 `return False` 转成隐藏，别真退出（见下方原生外壳节）。
3. 实测（6.2.1 / Windows）：两条路径的 `ADD/MODIFY/DELETE`、线程存活与 UI 可求值、无新增子进程、`stop` 后线程退出均通过。

## 原生外壳：任务栏 / 唤醒 / 全局热键

> 这些能力 pywebview 都不自带，按下面的判断顺序逐项补；每一步不成立就停在本步，不进下一步。

1. **要不要进任务栏？** 不要 → 先设 `WS_EX_TOOLWINDOW` 并清掉 `WS_EX_APPWINDOW`；仍闪一下按钮，是已创建的按钮没摘掉，再调 `ITaskbarList::DeleteTab`——**两步都要做**。
2. **关窗是退出还是隐藏？** 常驻后台 → `window.events.closing += handler`，`handler` 内 `return False` 取消关闭，再 `window.hide()`。
3. **二次双击要唤起已有实例？** → 命名互斥 + 命名事件/本地端口，见 [PPX 单实例实现](../examples/PPX/ppx_py/instance.py)（[解读](../examples/解读/07-ppx.md)）与 [StellarHub](../examples/StellarHub/README.md)，不重写。
4. **要全局唤起键？** → `RegisterHotKey`，在**有自己的消息泵**的线程注册并轮询 `PeekMessageW`；没有消息泵的工作线程注册成功也拿不到回调。

### 任务栏隐藏（6.2.1 实测，两步都验证过）

```python
import ctypes
import ctypes.wintypes as wt

GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = -20, 0x00000080, 0x00040000

u = ctypes.windll.user32
u.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]

hwnd = ctypes.c_void_p(window.native.Handle.ToInt32())
ex = u.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
u.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, (ex | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)

# 第一步只防新增；已存在的按钮必须显式 DeleteTab
class GUID(ctypes.Structure):
    _fields_ = [('Data1', ctypes.c_ulong), ('Data2', ctypes.c_ushort),
                ('Data3', ctypes.c_ushort), ('Data4', ctypes.c_ubyte * 16)]
CLSID_TASKBAR = GUID(0x56FDF344, 0xFD6D, 0x11D0, (0x95,0x8A,0,0x60,0x97,0xC9,0xA0,0x90))
IID_LIST = GUID(0x56FDF342, 0xFD6D, 0x11D0, (0x95,0x8A,0,0x60,0x97,0xC9,0xA0,0x90))
ole32 = ctypes.windll.ole32
ole32.CoInitialize(None)
p = ctypes.c_void_p()
ole32.CoCreateInstance(ctypes.byref(CLSID_TASKBAR), None, 1,
                       ctypes.byref(IID_LIST), ctypes.byref(p))
vt = ctypes.cast(p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vt[3])(p)          # HrInit
ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)(vt[5])(p, hwnd)  # DeleteTab
ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vt[2])(p)          # Release
```

> 实测 `HrInit` 与 `DeleteTab` 均返回 `0`，`WS_EX_TOOLWINDOW` 置位成功。

### 全局热键（6.2.1 实测，两方案）

pywebview 没有 `RegisterHotKey` 封装，须用 ctypes 自建。**先按下述顺序选型**，再照对应方案实现：

1. **要不要在热键回调里直接、同步地操作窗口 UI？** 不要 → 走 **方案 A（独立线程自泵）**，默认选它：热键逻辑与 GUI 解耦、不占 UI 线程、代码独立好维护。
2. **回调必须跑在 GUI 线程、要 hook 窗口过程？** 是 → 走 **方案 B（UI 线程 + WndProc）**，代价是要 `BeginInvoke` 回投注册 + 子类化窗口过程。
3. 两方案都禁止在回调里做阻塞 IO；方案 A 要动 UI 时用 `window.run_js(...)` / 事件回投，**不要在回调线程里同步 `evaluate_js`**（见 [02 JS↔Python 桥接](02-js-python-bridge.md)）。

#### 方案 A：独立线程 + 自泵消息（默认）

```python
WM_HOTKEY, MOD_CONTROL, MOD_ALT, VK_K = 0x0312, 0x0002, 0x0001, 0x4B

def hotkey_loop(ready, fired):
    # hWnd=NULL → 热键投递到「调用本函数的线程」队列；注册与消息泵必须在同一线程
    ok = u.RegisterHotKey(None, 1, MOD_CONTROL | MOD_ALT, VK_K)
    ready.set()
    if not ok:
        return
    msg = wt.MSG()
    while not fired.is_set():
        while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):  # PM_REMOVE
            if msg.message == WM_HOTKEY and msg.wParam == 1:
                fired.set()
            u.TranslateMessage(ctypes.byref(msg))
            u.DispatchMessageW(ctypes.byref(msg))
        time.sleep(0.02)
    u.UnregisterHotKey(None, 1)

threading.Thread(target=hotkey_loop, args=(ready, fired), daemon=True).start()
```

> **铁律（6.2.1 实测）**：`RegisterHotKey(None, ...)` 把热键绑到**调用线程的队列**。若在主线程注册、把泵放后台线程，按键永不触发（实测 hits=0）。注册与 `PeekMessageW` 循环必须在**同一个线程**。反例：注册成功但不泵消息时，`WM_HOTKEY` 滞留队列、回调不触发——「注册」不等于「可用」。

#### 方案 B：UI 线程 + WndProc 捕获

```python
# 1) RegisterHotKey(hwnd, ...) 必须在「拥有 hwnd 的 GUI 线程」调用。
#    pywebview 的 GUI 线程不是主线程，需用 native.BeginInvoke 把注册投回去，
#    直接在 worker 线程调会返回 False（实测 A_register=False）。
def register_on_ui():    return bool(u.RegisterHotKey(ctypes.c_void_p(hwnd), 101, MOD_CONTROL | MOD_ALT, VK_F9))

# 2) 子类化窗口过程，捕获 WM_HOTKEY（GUI 线程自动泵消息，无需自建循环）
from ctypes import WINFUNCTYPE
WNDPROC = WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
def wndproc(hwnd, msg, wp, lp):
    if msg == WM_HOTKEY and wp == 101:
        on_hotkey()          # 已在 GUI 线程，可直接操作窗口
    return u.CallWindowProcW(orig_wndproc, hwnd, msg, wp, lp)

# 3) 退出前 UnregisterHotKey(hwnd, 101) 并恢复原 WndProc
```

> **实测细节**：方案 B 经 `BeginInvoke` 注册后成功（A_register=True），`WM_HOTKEY` 在 GUI 线程（实测线程名 `Dummy-3`）被 WndProc 捕获、UI 仍可 `evaluate_js`（返回 4）。`window.native` 与 `BeginInvoke` 见 [01 窗口与生命周期](01-window-and-lifecycle.md)。

#### 两方案对比（6.2.1 实测）

| 维度 | A 独立线程自泵 | B UI 线程 + WndProc |
|---|---|---|
| 实测回调线程 | 后台线程 `Thread-5` | GUI 线程 `Dummy-3` |
| 注册调用 | `RegisterHotKey(None,...)`，注册与泵同线程 | `RegisterHotKey(hwnd,...)`，须 `BeginInvoke` 回投 GUI 线程 |
| 消息泵 | 自建 `PeekMessageW` 循环 | 复用 WinForms 消息循环，无需自建 |
| 回调能否直接操作 UI | 否，需 `run_js`/事件回投 | 是，已在 GUI 线程 |
| 与 GUI 耦合 | 低，逻辑独立 | 高，需子类化 WndProc |
| 代码复杂度 | 低 | 中（BeginInvoke + WndProc 子类化 + 恢复） |
| 选型 | **默认方案** | 仅当回调必须同步操作 UI 时 |

> 两方案通用：热键 ID 唯一、退出前 `UnregisterHotKey`（方案 A 用注册时的 hWnd/线程句柄，方案 B 用窗口 hwnd），避免影响同机其他实例。

**端到端验收**：两方案各起一个最小应用，注入真实按键，断言回调触发计数 + UI 仍可 `evaluate_js`；再各跑一次「注册成功但不泵消息 / 不在 GUI 线程注册 hwnd 热键」的反例，确认回调不触发。本机 6.2.1 两方案与两个反例均已实测通过。

---

## 交互与无障碍：套壳后和浏览器不一样的地方

> **适用场景**：应用要做全局快捷键、要照顾键盘/读屏用户、或要对含 WebView 的窗口截图。这些细节不会让程序报错，但会让"在浏览器里好好的"功能进了壳就失灵。来源：Microsoft WebView2 官方 `browser-features` / `accessibility` 文档、W3C WAI。

按出现顺序逐条核对；每条都是"浏览器默认有、WebView 里被关掉或改变"的形态：

1. **快捷键大批被关闭**：WebView2 默认关掉 `Ctrl+L`（地址栏）、`Ctrl+T/N/W`（标签/窗口）、`Ctrl+S`、`F1`、`Ctrl+F` 等一长串浏览器快捷键，且 Edge 更新时默认键位还可能变化。对策：设 `AreBrowserAcceleratorKeysEnabled=FALSE` 固定行为，需要的快捷键用 `AcceleratorKeyPressed` 事件自建响应（这也正是 [全局热键](#全局热键6.2.1-实测两方案) 一节要自己注册的原因）。
2. **无障碍树跨平台不一致**：辅助技术（读屏）靠 WebView 暴露的可访问性树来"看见"页面；Windows 上 WebView2 把页面 a11y 元素放在**独立窗口**、不是嵌进原生 UI 树，macOS/Linux 又各有差异。对策：关键交互别只靠视觉或纯 canvas，接受"a11y 表现需按平台实测"，无法接受时考虑原生控件承载关键流程。
3. **合成层截图有洞**：WebView 由系统合成、不由宿主绘制，所以对整窗截图 / 毛玻璃 / 背景特效时，WebView 所在区域可能是空白或读不到像素（源码层表现为需要专门的 `CapturePage` 单独截 WebView 内容）。对策：需要截图时用专门的 WebView 截图接口，别用通用窗口截图；视觉回归测试要覆盖 WebView 区域。
4. **键盘焦点在 WebView 与原生控件间切换**：Tab 焦点序列、快捷键冒泡规则按引擎而异，混合「原生控件 + 内嵌 WebView」界面要实测焦点往返与 Esc 关闭行为。

> 判据：把应用当「原生壳 + Web 内容」两套交互系统分别测；默认浏览器里天经地义的快捷键 / 读屏 / 截图，进了 WebView 都要重新验证。

---

## 进程内 CDP 调用配方（`CallDevToolsProtocolMethodAsync`，不暴露端口）

> **适用场景**：要在本进程内补一个 WebView2 尚未封装的能力（页面内查找、MHTML 快照、注入 CSS 等），又不想开 `--remote-debugging-port` 增加外部接管面。官方把此路定位为 CDP 三种用法之首（[官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)，辨析见 [pywebview-mcp 解读](../examples/解读/08-pywebview-mcp.md)——该案例走的是③外接端口，本文补①进程内调用的实操细节）。**仅 WebView2 系可用**（WebKit/GTK 后端无此 API）。

edgechromium 后端下拿到 `CoreWebView2` 对象后即可调用，但有三个官方文档不展开、实测必踩的约束：

1. **CoreWebView2 只允许 UI 线程访问**。pywebview 的 js_api 回调跑在后台线程，直接调用会异常；须用 WinForms 的 `Invoke` 把调用体投递到 UI 线程，并用 **holder dict** 把异步任务句柄带回调用线程：

```python
def _ui_invoke(window, fn) -> None:
    """把回调投递到 WinForms UI 线程执行（CoreWebView2 仅允许 UI 线程访问）。"""
    from System import Func, Type
    window.native.Invoke(Func[Type](fn))

def find_in_page(core, window, query: str) -> bool:
    holder = {}
    method, params = "FindInPage.findNext", {"query": query}

    def ui() -> None:
        try:
            import json as _j
            # 注意：参数是 JSON 字符串，不是 dict —— 直接传 dict 会抛类型不匹配
            holder["task"] = core.CallDevToolsProtocolMethodAsync(method, _j.dumps(params))
        except Exception:
            pass

    _ui_invoke(window, ui)                     # 调用体投递到 UI 线程
    task = holder.get("task")                  # 结果经 holder 跨线程带回
    if task is None:
        return False
    try:
        if not task.Wait(5000) or task.IsFaulted:    # Wait 设超时，IsFaulted 判失败
            return False
        json.loads(str(task.Result))           # task.Result 是 JSON 字符串，须再解析
        return True
    except Exception:
        return False
```

2. **取 `core` 的稳定通道**：`core = window.native.browser.webview.CoreWebView2`（须在 `CoreWebView2InitializationCompleted` 之后）。窗口内新增的第二个 WebView（如分屏窗格）是独立的 `WebView2` 控件，有自己的 `CoreWebView2`——同一方法要在它自己的 `CoreWebView2` 上再调一次，不会自动继承主窗格的调用。
3. **错误处理**：`task.Wait(ms)` 超时返回 `False`、`task.IsFaulted` 表失败，`str(task.Result)` 是 JSON 字符串须再 `json.loads`；UI 线程投递体内部要包 `try/except`，否则异常在 UI 线程上直接带崩主循环。

> 与③外接端口的取舍：自动化、截图、外部工具接管必须走③（跨进程）；本进程补能力优先走①（无端口暴露面）。两者用的 CDP 方法名相同，但①没有事件订阅通道（`CallDevToolsProtocolMethodAsync` 只发命令），要收事件（如对话框弹出）仍得走③或 WebView2 的对应原生事件。
