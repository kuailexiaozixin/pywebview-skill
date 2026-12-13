# 04 原生交互：对话框、菜单、拖放、下载、Cookie、托盘

> 基础签名（`FileDialog`、`Menu`/`MenuAction`/`MenuSeparator`、`get_cookies`）以上游 api 文档为准；本文件只记上游未收录的勘误、语义细节与实现边界，均经 6.2.1 源码或内省核对。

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

## 系统托盘

> **适用场景**：应用需要常驻后台、快速唤醒（如定时监控、消息提醒）。
> 关闭窗口时最小化到托盘而非退出，右键托盘图标显示菜单。
> **实现方式**：pywebview 无内置托盘，使用 `pystray` 第三方库（依赖 `Pillow` 提供图标），完整实现见下方代码。

> ⚠️ **已修正**：pywebview **没有**内置托盘 API（`webview.TrayIcon` 不存在，`create_window` 无 `tray` 参数）。系统托盘须用第三方库 **`pystray`**（配合 `Pillow` 提供图标）实现，并以独立进程运行避免阻塞 GUI 主线程。

```python
import pystray
from PIL import Image
import multiprocessing

_tray = None

def on_exit(w):
    w.destroy()
    if _tray:
        _tray.stop()

def run_tray(w):
    global _tray
    _tray = pystray.Icon(
        'myapp',
        Image.open('app.ico'),            # 托盘图标文件（需自备，建议 .ico/.png）
        '我的应用',
        pystray.Menu(
            pystray.MenuItem('显示', w.show),
            pystray.MenuItem('退出', lambda: on_exit(w)),
        ),
    )
    _tray.run()                            # 阻塞，直到 stop()

# 托盘在独立进程运行，避免阻塞 GUI 主线程
tray_proc = multiprocessing.Process(target=run_tray, args=(window,), daemon=True)
tray_proc.start()
```

> 依赖：`pip install pystray Pillow`。本节实现已验证 Windows / Edge 可用。

---
