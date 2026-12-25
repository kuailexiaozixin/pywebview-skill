# -*- coding: utf-8 -*-
"""pywebview 能力实证 demo：标准库 HTTP 服务 + pywebview 全流程自动验证。

验证目标（对应 skill-comparison-report.md 缺口编号）：
  A: Python DOM API —— window.dom.get_element / create_element / Element.append/text/classes/remove / ManipulationMode
  B: 无边框拖拽区 —— frameless + .pywebview-drag-region + settings['DRAG_REGION_SELECTOR']（新 API，旧 webview.DRAG_REGION_SELECTOR 已弃用）
  C: load_css / webview.settings 全字段 / window.state 双向同步 + 事件订阅(StateEventType)
  F: 应用代码使用 logging（而非 print）作为运行日志（PASS 断言输出仍用 print 便于外部采集）
  T: js_api 回调内同步 evaluate_js 的耗时（版本互等定性）
  W: 原生 HWND / DPI 缩放 / frameless 几何 / min_size 生效 / SetWindowRgn 读回
  E: 事件名清单（实例 events，核实 on_* 前缀是否已采用）
  S: js_api 精细控制（_serializable=False 嵌套类不暴露给 JS）
  H: 高频 api 调用（60 次连续调用耗时，6.0 callback 修复验证）

运行方式：python scripts/pywebview_capability_probe.py → 自动开窗、自动断言、自动销毁窗口，最后打印 ALL_PASS / SOME_FAIL 并以 0/1 退出。

依赖：仅 webview（pywebview 本体）；Win32 几何与 Region 断言在 Windows 上执行，其他平台自动跳过。测试页面由 Python 标准库 http.server 提供（DOM 锚点 + /healthz），不依赖任何 Web 框架；断言目标全部是 pywebview API——DOM API / drag-region / settings 全字段 / load_css / state 双向同步 / StateEventType / 回调求值计时 / 事件名清单 / _serializable 精细控制 / 高频 api 调用 / HWND 与 DPI / min_size / Region 读回。
"""
import ctypes
import ctypes.wintypes as wt
import logging
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("demo")

# ---------------------------------------------------------------- 测试页面（标准库 http.server，零 Web 框架依赖）
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402

TEST_HTML = """<!doctype html><html><head><title>Gap Demo</title></head><body>
<div class="pywebview-drag-region" id="dragbar" style="height:32px;background:#ddd;">drag me</div>
<div id="content">content-area</div>
<input id="state-input" value="">
<script>
window.__probeEval = null;
window.addEventListener('pywebviewready', async function () {
  pywebview.api.probe_eval().then(function (r) { window.__probeEval = r; })
    .catch(function (e) { window.__probeEval = {error: String(e)}; });
  // H 项：60 次连续 api 调用总耗时
  let t0 = performance.now();
  let ps = [];
  for (let i = 0; i < 60; i++) ps.push(pywebview.api.ping());
  await Promise.all(ps);
  window.__highFreqMs = Math.round(performance.now() - t0);
  // S 项：_serializable=False 的类不应出现在 api 暴露面
  window.__apiKeys = Object.keys(pywebview.api).sort().join(',');
  window.__hiddenVisible = typeof pywebview.api.hidden === 'object';
});
</script>
</body></html>"""

class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/healthz":
            body, ctype = b'{"ok": true}', "application/json"
        else:
            body, ctype = TEST_HTML.encode("utf-8"), "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):  # 静默访问日志
        pass

def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


PORT = _free_port()


def run_server():
    ThreadingHTTPServer(("127.0.0.1", PORT), _Handler).serve_forever()


def wait_port(port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.2)
    return False


# ---------------------------------------------------------------- pywebview 壳 + 自动化断言
import webview  # noqa: E402
from webview.dom import ManipulationMode  # noqa: E402
from webview.state import StateEventType  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []
IS_WIN = sys.platform == 'win32'


def check(name: str, cond: bool, detail: str = ""):
    RESULTS.append((name, bool(cond), detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}", flush=True)


class _HiddenAttr:
    """_serializable=False 的嵌套类：不应出现在 JS 的 pywebview.api 上。"""
    _serializable = False

    def secret(self):
        return 'SHOULD_NOT_APPEAR'


class ProbeApi:
    """供前端在 pywebviewready 后回调：计时 js_api 回调线程内的同步求值。"""

    hidden = _HiddenAttr()   # S 项：精细控制验证

    def probe_eval(self):
        t0 = time.time()
        result = webview.windows[0].evaluate_js('1+1')
        return {'result': result, 'seconds': round(time.time() - t0, 4)}

    def ping(self):          # H 项：高频调用靶子
        return 'pong'


class RECT(ctypes.Structure):
    _fields_ = [('l', ctypes.c_long), ('t', ctypes.c_long),
                ('r', ctypes.c_long), ('b', ctypes.c_long)]


state_events: list[tuple] = []


def on_state_change(event_type, key, value):
    state_events.append((event_type, key, value))


def verify(window: webview.Window):
    try:
        window.events.loaded.wait(20)
        time.sleep(1.0)  # 等 pywebviewready 桥接完成

        # ---------- Gap C-1: webview.settings 全字段 ----------
        expected_keys = {
            "ALLOW_DOWNLOADS", "ALLOW_FILE_URLS", "DRAG_REGION_SELECTOR",
            "DRAG_REGION_DIRECT_TARGET_ONLY", "DEFAULT_HTTP_PORT",
            "OPEN_EXTERNAL_LINKS_IN_BROWSER", "OPEN_DEVTOOLS_IN_DEBUG",
            "REMOTE_DEBUGGING_PORT", "IGNORE_SSL_ERRORS", "SHOW_DEFAULT_MENUS",
            "WEBVIEW2_RUNTIME_PATH",
        }
        check("C1.settings 全 11 字段", expected_keys <= set(webview.settings.keys()),
              f"keys={sorted(webview.settings.keys())}")

        # ---------- Gap B: drag-region 机制 ----------
        check("B1.settings['DRAG_REGION_SELECTOR'] 默认值",
              webview.settings["DRAG_REGION_SELECTOR"] == ".pywebview-drag-region")
        drag_els = window.dom.get_elements(".pywebview-drag-region")
        check("B2.页面存在拖拽区元素(frameless 窗口)", len(drag_els) == 1,
              f"count={len(drag_els)}")

        # ---------- Gap A: Python DOM API ----------
        content = window.dom.get_element("#content")
        check("A1.dom.get_element", content is not None and content.id == "content",
              f"tag={getattr(content, 'tag', None)}")
        check("A2.Element.text 读取", content.text.strip() == "content-area",
              f"text={content.text!r}")

        p1 = window.dom.create_element('<p id="p1">hello-dom</p>', parent=content,
                                       mode=ManipulationMode.LastChild)
        check("A3.dom.create_element+ManipulationMode", p1 is not None and p1.tag == "p")
        check("A4.新元素 text", window.dom.get_element("#p1").text == "hello-dom")

        p1.classes.append("marked")
        check("A5.Element.classes.append", "marked" in window.dom.get_element("#p1").classes)
        p1.style["color"] = "rgb(9, 9, 9)"
        check("A6.Element.style 写入", p1.style["color"] == "rgb(9, 9, 9)",
              f"color={p1.style['color']!r}")
        p1.remove()
        check("A7.Element.remove", window.dom.get_element("#p1") is None)
        check("A8.dom.body/document/window 句柄",
              window.dom.body is not None and window.dom.document is not None
              and window.dom.window is not None)

        # ---------- Gap C-2: load_css ----------
        window.load_css("#content { background-color: rgb(1, 2, 3); }")
        time.sleep(0.5)
        bg = window.evaluate_js(
            "getComputedStyle(document.getElementById('content')).backgroundColor")
        check("C2.load_css 注入生效", bg == "rgb(1, 2, 3)", f"bg={bg!r}")

        # ---------- Gap C-3: window.state 双向 + 事件 ----------
        window.state += on_state_change          # 订阅（__iadd__ 实证存在）
        window.state.py_key = "from-python"      # Python → JS
        time.sleep(0.8)
        js_val = window.evaluate_js("window.pywebview.state.py_key")
        check("C3.state Python→JS 同步", js_val == "from-python", f"js={js_val!r}")

        window.evaluate_js("window.pywebview.state.js_key = 'from-js'")  # JS → Python
        deadline = time.time() + 5
        while time.time() < deadline and getattr(window.state, "js_key", None) != "from-js":
            time.sleep(0.2)
        check("C4.state JS→Python 同步",
              getattr(window.state, "js_key", None) == "from-js",
              f"py={getattr(window.state, 'js_key', None)!r}")
        time.sleep(0.5)
        change_keys = [k for (t, k, v) in state_events if t == StateEventType.CHANGE]
        check("C5.state 事件订阅(StateEventType.CHANGE)",
              "py_key" in change_keys, f"events={state_events}")
        window.state -= on_state_change          # __isub__ 退订

        # ---------- 业务健康端点（冒烟口径） ----------
        # 注意：evaluate_js 的代码被包裹进普通函数，不能用顶层 await（实证：SyntaxError）
        import urllib.request
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/healthz", timeout=5) as resp:
            check("S1.业务健康端点 /healthz==200", resp.status == 200, f"status={resp.status}")

        # ---------- T1: js_api 回调内同步求值计时（版本互等定性） ----------
        deadline = time.time() + 6
        probe = None
        while time.time() < deadline:
            probe = window.evaluate_js('window.__probeEval')
            if probe:
                break
            time.sleep(0.2)
        seconds = probe.get('seconds') if isinstance(probe, dict) else None
        check("T1.回调内 evaluate_js 计时 <500ms",
              seconds is not None and seconds < 0.5, f"probe={probe}")

        # ---------- T2: 跨线程 evaluate_js（CDP/驱动线程亲和的对照探针） ----------
        # 从非 UI 线程调用 evaluate_js，记录成功与否——这是「驱动侧线程亲和」在
        # pywebview 本体的对应能力：若连 pywebview 自身都不允许跨线程，外部 driver
        # 更须单 worker 串行。只记读数、不假定结论，便于对照 CDP 驱动的行为。
        cross = {}

        def _cross_thread():
            try:
                cross['v'] = window.evaluate_js('1+1')
                cross['ok'] = True
            except Exception as e:
                cross['ok'] = False
                cross['err'] = str(e).splitlines()[0][:80]

        t = threading.Thread(target=_cross_thread, daemon=True)
        t.start()
        t.join(timeout=5)
        check("T2.跨线程 evaluate_js 有确定结果",
              cross.get('ok') or bool(cross.get('err')),
              f"result={cross.get('v', cross.get('err', 'timeout'))}")

        # ---------- E1: 事件名清单（核实 on_* 前缀是否已采用） ----------
        ev_names = sorted(n for n in dir(window.events) if not n.startswith('_'))
        check("E1.事件名为无 on_ 前缀（6.2.1）",
              'minimized' in ev_names and 'on_minimized' not in ev_names,
              f"events={ev_names}")

        # ---------- S1: _serializable=False 精细控制 ----------
        api_keys = window.evaluate_js('window.__apiKeys')
        hidden_visible = window.evaluate_js('window.__hiddenVisible')
        check("S2._serializable=False 嵌套类不暴露",
              (not hidden_visible) and 'hidden' not in (api_keys or ''),
              f"apiKeys={api_keys} hiddenVisible={hidden_visible}")

        # ---------- H1: 高频 api 调用（6.0 callback 修复验证） ----------
        hf_ms = window.evaluate_js('window.__highFreqMs')
        check("H1.60 次连续 api 调用 <500ms（6.0 已修掉帧）",
              hf_ms is not None and hf_ms < 500, f"60calls={hf_ms}ms")

        # ---------- W1-W5: Win32 几何 / HWND / Region 读回 ----------
        if IS_WIN:
            u = ctypes.windll.user32
            g = ctypes.windll.gdi32
            g.CreateRectRgn.restype = ctypes.c_ssize_t
            g.CreateRectRgn.argtypes = [ctypes.c_int] * 4
            g.GetRgnBox.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            g.DeleteObject.argtypes = [ctypes.c_void_p]
            u.GetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            u.GetWindowRgn.restype = ctypes.c_int
            u.GetDpiForWindow.argtypes = [ctypes.c_void_p]
            u.GetDpiForWindow.restype = ctypes.c_uint

            def box(hwnd):
                probe_rgn = g.CreateRectRgn(0, 0, 0, 0)
                u.GetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(probe_rgn))
                r = RECT()
                g.GetRgnBox(ctypes.c_void_p(probe_rgn), ctypes.byref(r))
                g.DeleteObject(ctypes.c_void_p(probe_rgn))
                return [r.r - r.l, r.b - r.t]

            hwnd = window.native.Handle.ToInt32()
            check("W1.native HWND 可取", hwnd > 0, f"hwnd={hwnd}")
            scale = u.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96
            check("W2.DPI 缩放比 >0", scale > 0, f"scale={scale}")
            outer, client = RECT(), RECT()
            u.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(outer))
            u.GetClientRect(ctypes.c_void_p(hwnd), ctypes.byref(client))
            check("W3.frameless outer==client",
                  (outer.r - outer.l, outer.b - outer.t) == (client.r - client.l, client.b - client.t),
                  f"outer={outer.r-outer.l}x{outer.b-outer.t}")
            window.resize(40, 40)
            time.sleep(0.5)
            w = RECT()
            u.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(w))
            expected = int(40 * scale)
            check("W4.min_size=(40,40) 生效（物理像素）",
                  (w.r - w.l, w.b - w.t) == (expected, expected),
                  f"actual={w.r-w.l}x{w.b-w.t} expected={expected}x{expected}")
            region = g.CreateRectRgn(0, 0, int(60 * scale), int(30 * scale))
            u.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
            u.SetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(region), True)
            time.sleep(0.3)
            got = box(hwnd)
            check("W5.Region 读回 GetRgnBox",
                  got == [int(60 * scale), int(30 * scale)], f"box={got}")
            full = g.CreateRectRgn(0, 0, 10000, 10000)
            u.SetWindowRgn(ctypes.c_void_p(hwnd), ctypes.c_void_p(full), True)

    except Exception as e:  # noqa: BLE001
        log.exception("verify 阶段异常")
        check("EXC.无未捕获异常", False, repr(e))
    finally:
        window.destroy()


def _cleanup_private_mode_dir() -> None:
    """pywebview 6.x private_mode 会在 cwd 误建字面量目录 %SystemDrive%/\n
    ProgramData/Microsoft/Windows/Caches（环境变量未展开）。仅当该目录树
    确认为空时删除，绝不触碰真实系统盘同名路径。"""
    stray = Path.cwd() / "%SystemDrive%"
    try:
        if not stray.is_dir():
            return
        # 递归确认整棵树无任何文件后再删，避免误删用户数据。
        if any(p.is_file() for p in stray.rglob("*")):
            log.warning("stray %%SystemDrive%% dir has files; skip cleanup")
            return
        shutil.rmtree(stray)
        log.info("cleaned stray private-mode dir: %s", stray)
    except OSError as e:
        log.debug("stray dir cleanup skipped: %s", e)


def main() -> int:
    threading.Thread(target=run_server, daemon=True).start()
    if not wait_port(PORT):
        print("[FAIL] server 未在 15s 内就绪", flush=True)
        return 1
    log.info("test server ready on 127.0.0.1:%s", PORT)

    # 根治 %SystemDrive%：给一个明确的、干净的 storage_path，绕开
    # pywebview 6.x private_mode 下 tempfile.TemporaryDirectory().name 的坏路径
    # （实测：默认 private_mode 会在 cwd 误建字面量目录，传 storage_path 则不会）。
    # 用 TemporaryDirectory 对象保住引用，退出时自动回收。
    storage = tempfile.TemporaryDirectory(prefix="pwv-probe-storage-")
    try:
        window = webview.create_window(
            "gap-demo", f"http://127.0.0.1:{PORT}/",
            width=480, height=360, frameless=True, shadow=False, easy_drag=False,
            min_size=(40, 40), js_api=ProbeApi(),  # 真实启用 drag-region + 形态切换场景
        )
        webview.start(verify, window, storage_path=storage.name)
    finally:
        # 无论 verify/start 是否异常，都先兜底清理历史空壳，再回收 storage。
        _cleanup_private_mode_dir()
        storage.cleanup()

    ok = all(passed for _, passed, _ in RESULTS) and len(RESULTS) >= 18
    print(f"RESULT_COUNT={len(RESULTS)}", flush=True)
    print("ALL_PASS" if ok else "SOME_FAIL", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
