# 官方案例解读 · Serverless 直调骨架

> 以官方 `todos/` 为样本，说明如何用内置 Bottle 静态服务加 `js_api` 控制器构建零后端依赖的纯本地工具。选型对照见 [官方案例解读总索引](README.md)，前后端分离形态见 [Flask 前后端分离骨架](09-Flask前后端分离骨架.md)。

```python
import webview

"""
An example of serverless app architecture
"""


class Api:
    def addItem(self, title):
        print(f'Added item {title}')

    def removeItem(self, item):
        print(f'Removed item {item}')

    def editItem(self, item):
        print(f'Edited item {item}')

    def toggleItem(self, item):
        print(f'Toggled item {item}')

    def toggleFullscreen(self):
        webview.windows[0].toggle_fullscreen()


if __name__ == '__main__':
    api = Api()
    webview.create_window('Todos magnificos', 'assets/index.html', js_api=api, min_size=(600, 450))
    webview.start(ssl=True)
```

要点：

- **业务方法全 `print`**：`addItem` / `removeItem` / `editItem` / `toggleItem` 均只 `print`（本地工具的「伪后端」），仅 `toggleFullscreen` 经 `webview.windows[0].toggle_fullscreen()` 反控窗口。
- 相对路径 `assets/index.html` 触发**内置 Bottle server 只服务静态文件**（`serves_files=True`），业务逻辑全走 js_api；前端 `assets/script.js`经 `pywebview.api.addItem(title).then(...)` 调后端，`assets/index.html`+ `assets/styles.css`渲染 UI。
- `min_size=(600, 450)`：显式覆盖缺省 `(200, 100)`（见 [窗口几何与视觉控制](03-窗口几何与视觉控制.md) 的最小尺寸节）。
- `webview.start(ssl=True)`：`assets/` 经 `https://localhost` 服务（自签证书由 `__init__.py` 生成），让前端 `localStorage` / 第三方 cookie 在安全上下文中可用；本示例仅 `ssl=True`、未改 `private_mode`，静态数据随临时目录清理；需把 cookie/localStorage 持久化到磁盘并跨运行保留时，另按 [内容与 DOM](04-内容与DOM.md) 的 cookies 节加 `private_mode=False` 与固定 `http_port`。
- **Android 打包配置 `buildozer.spec`** 的逐行要点归入打包专题，见 [打包与冻结](07-打包与冻结.md) 的 Android 节。

- 直接拷 `main.py` + `assets/`，把 `Api` 方法体换成业务逻辑；`toggleFullscreen` 这类反控窗口的方法保留。
- 桌面分发走 [打包与冻结](07-打包与冻结.md) 的 PyInstaller 节；Android 分发走其 buildozer 节。
