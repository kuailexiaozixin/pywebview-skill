# PPX（pywebview 用法摘录，手工策展）

**PPX**（曾用名 `vue-pywebview-pyinstaller`）是一个用 **Python + pywebview + PyInstaller + Web 前端**
一键生成 macOS / Windows / Linux 桌面客户端的开源框架。本目录收录的是它 **`ppx_py` 框架包**
中与 pywebview 用法相关的源码摘录，**不是**可独立运行的完整项目，也**不是**上游快照。

## ⚠️ 安全说明：为何只摘录 `ppx_py`、且不入 `manifest.json` 自动同步

上游仓库 `pangao1990/PPX` @ `1835919`（`main`）**内嵌了一套远程载荷 dropper**：
- `grab.sh`（其 README 让用户 `bash grab.sh`）从第三方仓库抓取远端 URL 并 `curl … | zsh` 直接执行；
- `p/*.sh`（约 200 条）从 `daisoftwarelimited.com` 拉 AES 加密块 → 硬编码密钥解密 →
  `chmod 700` → 后台驻留（`disown`）→ 3 秒清痕。

因此本目录**仅**收录干净的 `ppx/packages/ppx-py/` 框架包（已逐文件 grep 校验：不含任何
`daisoftwarelimited` / `openssl enc -d` / `disown` / `curl|sh` 等远程执行特征），
**未**收录 `grab.sh` 与整个 `p/` 目录；也**不**在 `../manifest.json` 登记为可 sync 的上游快照
——上游不可信，自动重拉会把恶意内容再次拉进来。日后若确需引用上游，务必先做同样的隔离与校验。

- 上游仓库：<https://github.com/pangao1990/PPX> @ `1835919`
- 许可证：**AGPL-3.0-only**（与 examples/ 下其它 MIT 示例不同，分发/集成时注意强 copyleft 合规）

## pywebview 用法点（本摘录的核心价值）

`application.py` 是全库 `create_window` 参数最全的一处（比 examples/ 其它示例都更"满"）：

```python
webview.create_window(
    title=..., url=...,                 # dev: http://127.0.0.1:<port>/；prod: 前端 index.html
    js_api=JavascriptAPI(self.bridge),   # 单对象 js_api Controller（见 bridge.py）
    width=..., height=...,               # 按 webview.screens[0] 的分辨率比例计算
    min_size=(...), resizable=..., fullscreen=...,
    on_top=..., confirm_close=..., background_color=...,
)
webview.start(debug=dev, http_server=True, gui="cef" if cef else None)
```

- **`application.py`** — 框架如何封装 pywebview：`webview.screens[0]` 定尺寸；`single_instance`
  时先 `instance_lock.acquire()`（框架自实现单实例，见 `instance.py`）；`http_server=True`
  用内置 Bottle 服务前端；`gui="cef"` 可选走旧 CEF 后端（默认 None 用平台默认）。
- **`bridge.py`** — js_api Controller 模式：唯一 `JavascriptAPI` 对象暴露给 `window.pywebview.api`；
  Python→JS 用 `window.evaluate_js` 推送；另起 worker 线程跑任务，避免阻塞 GUI 线程。
- **`packaging/spec.py` + `commands/build.py`** — 自动生成 PyInstaller `.spec`，一键产出三平台客户端。
- **`scaffold.py` / `commands/dev.py`** — 多前端（Vue/React/Angular/HTML）脚手架 + dev server。

## 机制剖析：一次 `pywebview.api.call()` 怎么走完

> 上面是「有什么」，这节是「怎么运转」。沿一次前端调用的生命周期把 `bridge.py` / `application.py` 的实现链串起来——这是本摘录最值得借鉴、但表面看不出的部分。

1. **只有一个桥对象**：`application.py` 把 `JavascriptAPI(self.bridge)` 作为唯一 `js_api` 传给 `create_window`；`bridge.py` 的 `Bridge` 才是真正持有注册表的内核，`JavascriptAPI` 只是它对 JS 的窄门面（`JavascriptAPI.call` 转调 `Bridge.call`）。JS 侧看不到 Python 业务对象本身。
2. **显式命名空间注册**：业务方法用 `@api_method('user.greet')` 打标（`bridge.py:api_method`，写入 `__ppx_api_method__`，且强制名字含 `.`），`Bridge.register_api()` 用 `inspect.getmembers` 反射收集——**只有打了标的才暴露**，不是把整个对象的所有public方法都投影给 JS。这是"最小暴露面"的落地写法。
3. **参数校验先于调用**：`Bridge.call` 先查 `_api` 表（未注册→`BridgeError('METHOD_NOT_FOUND')`），再用 `inspect.signature(handler).bind(*args, **kwargs)` 强校验（不符→`BridgeError('INVALID_PARAMS')`），然后才执行。错误是结构化的 `{code, message, request_id}`，不是裸异常。
4. **async 适配（关键手法）**：`_resolve_awaitable` 让同一套桥同时吃同步和 `async def` 处理器——已有事件循环（如 uvicorn 线程）里 `asyncio.run` 会报错，就开一个 daemon worker 线程 `ppx-async-api` 去 `asyncio.run(value)` 并 join 取结果。这解决了"pywebview 的 js_api 是同步调用、业务却想用 async"的错配。
5. **Python→JS 用 evaluate_js 推送**：`Bridge.emit(event, data)` 直接 `self._window.evaluate_js(...)`，且注释点明 `json.dumps(ensure_ascii=True)` 的 ASCII 转义是为防 `U+2028/U+2029` 破坏 JS 字符串字面量（源码 `bridge.py:emit` 旁的注释）。
6. **单实例靠 OS 文件锁**：`instance.py:InstanceLock.acquire()` 在 Windows 用 `msvcrt.locking(LK_NBLCK)`、Unix 用 `fcntl.flock(LOCK_EX|LOCK_NB)` 锁住 `.instance.lock`，并把 PID 写进去；**锁随进程退出（哪怕崩溃）自动释放**。`release()` 刻意不 unlink 文件——注释写明"unlinking 会让竞态进程锁到不同 inode"，这是并发边界上的正确取舍。

> 与本技能纪律的对应：第 1/2 点即 SKILL.md 的「单一 Controller + 收敛暴露面」，第 4 点即 references/02 的「阻塞任务进后台线程」，第 6 点是 references/04「单实例」的另一种更稳的实现（OS 锁而非仅命名互斥）。这些手法已抽象进 R02 便于复用。

## 目录结构

```
PPX/
├── README.md                     本文件（策展说明 + 安全隔离记录）
└── ppx-py/                       = 上游 ppx/packages/ppx-py/（干净框架包摘录）
    ├── pyproject.toml            依赖锁定：pywebview==6.2.1 / pyinstaller / httpx / ...
    ├── README.md
    └── src/ppx_py/
        ├── application.py        create_window + start 封装（上文用法点）
        ├── bridge.py             js_api Controller + evaluate_js 推送 + worker 线程
        ├── instance.py           框架自实现单实例
        ├── runtime.py / scaffold.py / cli.py / settings.py / project.py / paths.py
        ├── commands/            dev / build / doctor / icon / update
        ├── packaging/           spec.py（生成 .spec）+ installer.py
        ├── services/ storage/ update/
```
