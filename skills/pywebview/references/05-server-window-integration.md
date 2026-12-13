# 05 本地服务与原生窗口集成

> 上游 `guide/architecture.md` 已覆盖四种骨架（内置 server + JS API、自有框架、HTML 字符串、远程 URL）；本文件只记「自有框架服务 + 原生窗口」形态的启动顺序、就绪等待、端口竞争与退出清理，均经本机实测（标准库 HTTP 服务 + 原生窗口质检脚本，见 06）。



源代码项目的桌面入口位于 `src/main.py`。先启动 uvicorn，再等本地 HTTP 服务就绪，最后创建 pywebview 窗口。绑定地址统一使用 `127.0.0.1`。

```python
import os
import threading
import time
from pathlib import Path

import requests
import uvicorn
import webview

PROJECT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"
PORT = int(os.environ.get("PORT", "5001"))

from app import app


def wait_for_server(url: str, timeout: int = 30) -> bool:
    for _ in range(timeout):
        try:
            requests.get(url, timeout=1)
            return True
        except requests.RequestException:
            time.sleep(1)
    return False


def run_server() -> None:
    uvicorn.run(app, host="127.0.0.1", port=PORT, reload=False)


if __name__ == "__main__":
    threading.Thread(target=run_server, daemon=True).start()
    if not wait_for_server(f"http://127.0.0.1:{PORT}/healthz"):
        raise RuntimeError("本地服务未能及时启动")
    webview.create_window("我的应用", f"http://127.0.0.1:{PORT}")
    webview.start(debug=True)
```

`webview.start()` 阻塞主线程；源服务运行在 daemon 线程中，窗口关闭后进程可以退出。若使用 pywebview 的启动回调，先确认服务线程的退出行为符合项目要求。

## 3. 端口与服务就绪

固定端口可能被占用。可通过 `launcher.json` 或环境变量配置端口，或使用 `socket` 检查可用端口。选择端口后，应把同一个值传给 uvicorn 与 `create_window()`。端口探测与绑定之间仍可能发生竞争，因此捕获并记录绑定错误。

窗口创建前请求 `/healthz`，确认应用层服务已经就绪；不要只等待固定秒数。健康检查端点应轻量并避免依赖耗时的外部操作。

## 6. 退出与伴随服务

关闭窗口后，daemon uvicorn 线程随主进程退出。若应用启动了外部业务服务，应由 `launcher.json` 的 `side_processes` 管理，声明工作目录与就绪端口，并在退出时终止这些子进程。不要只检查主 HTTP 服务；还要检查关键后台服务的业务健康端点。

## 9. 常见联调问题

| 现象 | 常见原因 | 检查方式 |
|---|---|---|
| 窗口白屏，HTTP 不通 | 服务未启动、端口被占用或入口导入失败 | 查看启动器日志并请求 `/healthz` |
| 浏览器能访问但窗口白屏 | 创建窗口早于服务就绪、WebView2 缺失或 URL 配置错误 | 检查健康等待、`127.0.0.1` 地址与 WebView2 Runtime |
| 关闭窗口后进程仍在 | 服务或伴随进程使用非 daemon 线程且未清理 | 检查线程、`side_processes` 退出清理 |
| 页面链接返回 404 | 前端 URL 与显式注册的后端路由不一致 | 运行路由链路检查并修正路径 |
| 静态资源 404 | 路由映射与源项目目录不一致 | 从 `SRC_DIR` 检查目标文件与静态路由配置 |

带业务后端交互的模态框必须使用已注册路由；所有 `hx_get`、`href` 与 `action` 都应通过路由链路检查。

冻结构建不在本技能范围（见 01 文档）。
