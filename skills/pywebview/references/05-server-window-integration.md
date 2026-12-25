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

## 进阶：把壳设计成可复用自动化面（长驻 CDP 壳）

> 前面的启动序（起服务→就绪→建窗口）适用于「壳随应用生灭」。当自动化取数/驱动要**独立于用户窗口**、且可能被应用进程与外部工具**共同复用同一壳**时，须把壳本身设计成一个长驻、可复用的服务面，而不是每次新起一个窗口。以下为架构纪律（与后端引擎无关）；`private_mode`/`storage_path` 的坑与 `REMOTE_DEBUGGING_PORT` 写法约束见 [06 窗口质检](06-window-qa-tooling.md) 与 [03 DOM 与样式](03-dom-and-styling.md)，不在此重复。

- **壳即服务，锚窗与 worker 页解耦**：壳是长驻的取数/自动化面；用户可见的「锚窗」与后台干活的「worker 页」分离。锚窗给用户看，worker 页专管导航/取数，不干扰前台任务。
- **壳端口自举**：起壳前先探测可用端口（在用端口静默避让、失效旧壳不强行接管），把最终端口同时写进应用与外部自动化的连接面——不要让两侧各猜一个端口。
- **worker 页跨子进程复用**：同一壳的 worker 页**只在进程树首次进入时新建一次**；后续子进程复用，不反复 `new_page`。`close_worker` 只清理「本进程独占」的页，**不得关闭被跨进程共享的 worker 页**（否则下一个子进程进入时找不到页、被迫重建，产生闪烁）。
- **首次/崩溃重建时的静默创建（实测 6.2.1 + WebView2）**：pywebview 是「一个 `Window` 对应一个原生窗口」的宿主；即使主窗口 `hidden=True`，经 CDP 调 `context.new_page()` 或 `Target.createTarget(background=True)` 仍会弹出新的可见 WebView2 顶层窗口（导航后即显示目标站点，干扰用户前台任务）。须在新建页前后采集可见窗口句柄差集，对新出现的顶层窗口立即 `ShowWindow(hwnd, SW_HIDE)`；非 Windows 平台为空操作。通过本地 HTTP 服务加载业务路由时，向 `create_window` 传完整绝对 URL（如 `http://127.0.0.1:<port>/...`）：实测传 `/original?...` 这类相对路由会白屏（窗口标题可从 query 取到，但页面不加载）；本地文件路径仍按各后端既有规则处理。
- **复用快路径保留可见性语义**：当壳可复用（快路径命中）时，若本次调用要求「弹出可见窗口」（如 `--visible`），不得因「壳已就绪」而直接短路返回——可见性需求必须仍被满足，否则双击入口会闪退（壳复用了，但用户要的窗口没出来）。
- **CDP 端口是共享自动化面**：应用进程与外部工具（Playwright `connect_over_cdp` 等）走同一 CDP 端口驱动同一壳；驱动约束（单 worker 线程持唯一 engine、线程亲和）见 [09 内置 Playwright 自指自动化](../examples/解读/09-内置Playwright自指自动化.md)。

**判据**：壳可被应用与外部工具同时复用；worker 页全程只建一次；任何「壳已就绪」的短路都不吞掉调用方的可见窗口需求。

这是「取数类/自动化类」桌面应用不踩就翻车的架构层——缺它，壳会随每次调用反复起灭、子进程各建各的页、复用路径把可见窗吞掉。

冻结构建不在本技能范围（见 01 文档）。
