"""main.py — 通用入口（pywebview + 本地服务/文件）

生成后通常不需要修改。窗口路径由 app 模块的 MODE 约定决定（见
templates/backends/README.md 的「契约」一节）：
  MODE="asgi"   ：app 为 ASGI 对象 → uvicorn 服务 + 原生窗口
  MODE="wsgi"   ：app 为 WSGI 可调用对象 → wsgiref 线程服务 + 原生窗口
  MODE="static" ：无 HTTP 服务，app 导出 WINDOW 字典（url/html/js_api）
与后端框架无关：FastHTML / FastAPI / Starlette / Flask / 静态页均适用。
wxui-less 分叉：SERVER_ONLY=1 只在 asgi/wsgi 模式有效（直接运行服务）；
static 模式无服务时以本地文件窗口或无头探针冒烟（见阶段 9）。
功能特性：
  - wait_for_server：等待 HTTP 服务就绪再开窗（避免白屏），仅 asgi/wsgi
  - 双包结构支持：扁平 src/app.py 或嵌套 src/<pkg>/app.py
  - 自动端口探测：find_free_port 避免端口冲突
"""
import os, webview, threading, socket, signal
from pathlib import Path

RESOURCE_DIR = Path(__file__).resolve().parent
DATA_DIR = RESOURCE_DIR.parent
_src = str(RESOURCE_DIR)

def find_free_port(start: int = 5001, end: int = 6000) -> int:
    """自动探测空闲端口"""
    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(('127.0.0.1', port)) != 0:
                return port
    raise RuntimeError("未找到可用端口")

def wait_for_server(url: str, timeout: int = 30) -> bool:
    """等待 HTTP 服务就绪（应用层响应才算真正就绪），仅 asgi/wsgi"""
    import time, urllib.request, urllib.error
    for _ in range(timeout):
        try:
            urllib.request.urlopen(url, timeout=1)
            return True
        except Exception:
            time.sleep(1)
    return False

def _load_app_module():
    """导入 app 模块：扁平 src/app.py 或嵌套 src/<pkg>/app.py"""
    try:
        import app as _m
        return _m
    except ImportError:
        import importlib
        _src_dir = Path(_src)
        for _p in sorted(os.listdir(_src_dir)):
            _pkg_path = _src_dir / _p
            if _pkg_path.is_dir() and not _p.startswith("_") and (_pkg_path / "app.py").exists():
                return importlib.import_module(f"{_p}.app")
        raise ImportError("未找到 app 模块：检查 src/ 下是否存在 app.py 或 <pkg>/app.py")

def start() -> None:
    """供 pyproject.toml [project.scripts] 注册的入口函数"""
    _mod = _load_app_module()
    mode = getattr(_mod, "MODE", "asgi")

    if mode == "static":
        window_cfg = getattr(_mod, "WINDOW", None)
        if not isinstance(window_cfg, dict):
            raise RuntimeError("static 模式要求 app.py 导出 WINDOW 字典（url 或 html，js_api 可选）")
        # 仅服务模式在 static 下无意义：直接打开本地窗口
        webview.create_window("__APP_TITLE__", **window_cfg)
        webview.start()
        return

    PORT = int(os.environ.get("PORT", 0)) or find_free_port()
    url = f"http://127.0.0.1:{PORT}"
    print(f"[OK] 服务启动：{url}")
    print("[INFO] 关闭窗口或按 Ctrl+C 退出")

    _server_instance = None
    def _cleanup(*args):
        if _server_instance:
            _server_instance.should_exit = True
        print("[INFO] 正在退出...")
        os._exit(0)
    signal.signal(signal.SIGINT, _cleanup)

    app = getattr(_mod, "app")
    if mode == "asgi":
        import uvicorn
        _config = uvicorn.Config(app, host="127.0.0.1", port=PORT, reload=False)
        _server_instance = uvicorn.Server(_config)
        run_server = _server_instance.run
    elif mode == "wsgi":
        from wsgiref.simple_server import make_server
        _srv = make_server("127.0.0.1", PORT, app)
        _server_instance = _srv
        run_server = _srv.serve_forever
    else:
        raise RuntimeError(f"未知 MODE={mode!r}：应为 asgi / wsgi / static")

    if os.environ.get("SERVER_ONLY") == "1":
        print("[INFO] SERVER_ONLY 模式：不创建桌面窗口，直接运行 HTTP 服务")
        run_server()
        return

    threading.Thread(target=run_server, daemon=True).start()
    if not wait_for_server(url):
        print("[WARN] 服务启动超时，仍尝试打开窗口")

    webview.create_window("__APP_TITLE__", url)
    webview.start()

if __name__ == "__main__":
    start()
