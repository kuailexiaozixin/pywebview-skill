# pywebview 技能上游同步日志

## 自研内容变更

> 本区记录自研文档/脚本的改动，与下方上游快照同步条目分开。

| 日期 | 范围 | 变更摘要 |
|---|---|---|
| 2026-12-26 | `SKILL.md` / `references/01` / `scripts/check_self_authored_contract.py` / `scripts/track_upstream.py` | 补「复用旧壳的 CDP 握手判据」（页面级求值与不叠加双壳）；新增自研文件防覆盖契约并串入 `track_upstream.py` 第 4 线；解读文档复核随每次 sync 在 SYNCLOG 记录 |
| 2026-12-21 | `SKILL.md` / `examples/解读/08,09` | 清除过程痕迹（时点标注/实测标签/PASS 叙事）与重复实证小结；08 补 CDP host 绑定坑与 Origin 两套方案、09 新增内置 Playwright 自指自动化 |
| 2026-12-15 | `SKILL.md` / `CODEMAP.md` / `README.md` / `references/01-04,06-07` / `scripts/pywebview_capability_probe.py` | 校正托盘进程写法、HWND 取法、求值互等的版本定性；就近补入形态裁剪、首帧遮罩、投递纪律、原生外壳与构建隔离；阶段编排、诊断表与探针同步扩充；四项端到端实测通过 |
| 2026-12-15 | `SKILL.md` / `CODEMAP.md` / `references/01-04,07` / `scripts/pywebview_capability_probe.py` | issues 深度研究驱动的第二轮：R04 补全局热键两方案（独立线程自泵 / UI 线程 WndProc）对比与选型；区分 js_api 掉帧(6.0 已修)与求值互等；blocking handler 平台例外 + 实测挂起边界；透明三坑 / Window 不可序列化官方定性 / `_serializable` 精细控制 / 动态拖拽区 / 打包三症状 / 窗口居中回归；诊断表补 6 行、探针补 E/S/H 三组断言；事件名 `on_*` 前缀经实测确认未采用（issue 结论过时） |

## 上游同步记录

| 日期 | 来源 | 方式 | 新 commit | 规模 |
|---|---|---|---|---|
| 2026-11-26 | pywebview-core | 初始快照 | 696dfe67edc7 | git clone |
| 2026-11-26 | pywebview-react-boilerplate | 初始快照 | 355d5598ab18 | git clone |
| 2026-11-26 | stellarhub | 初始快照 | 4ca400d48539 | git clone |
| 2026-11-26 | watermark-remover-ai | 初始快照 | 127108a5bff1 | tarball |
| 2026-11-26 | autorewarder | 初始快照 | ffbe0fe0b419 | git clone |
| 2026-11-26 | python-desktop-app | 初始快照 | fbebf85131e2 | git clone |
| 2026-11-26 | python-desktop-app | 移除（3.x 过时示例） | - | 目录删除 + manifest/track/README 清理 |
| 2026-11-26 | KLinePlayground | tarball | 6b2166d4be20 | 33 文件 |
| 2026-11-26 | littodoo | tarball | bcd646a93a7a | 30 文件 |
| 2026-11-29 | pywebview-mcp | tarball | 0da11a2671da | 21 文件 |
| 2026-12-20 | webview2-docs | subtree/tree-api | 0376a3762133 | 337 文件 |
| 2026-12-20 | pywebview-core | tarball | 3b5606715bb3 | 256 文件 |
| 2026-12-20 | stellarhub | tarball | 539ff2ef459c | 843 文件 |
| 2026-12-20 | autorewarder | tarball | c7d1bb82109c | 81 文件 |
| 2026-12-23 | autorewarder | tarball | 93951f27ba7f | 81 文件 |
| 2026-12-26 | autorewarder | tarball | e2bd993ecd14 | 81 文件 |
| 2026-12-28 | android-webview-docs | subtree/tree-api | f53a8936959f | 35 文件 |
