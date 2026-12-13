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
