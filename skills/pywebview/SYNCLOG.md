# pywebview 技能上游同步日志

## 自研内容变更

> 本区记录自研文档与根目录同步机制脚本的改动，与下方上游快照同步条目分开。
> 注：2026-12-28 前条目中的 `references/`、`CODEMAP.md`、`examples/解读/`、`scripts/`、`templates/` 均为历史路径；其中 `references/`、`CODEMAP.md`、`templates/` 与 `scripts/` 下非同步脚本已移除，三份同步脚本已迁至根目录。

| 日期 | 范围 | 变更摘要 |
|---|---|---|
| 2026-12-31 | `check_self_authored_contract.py` / `manifest.json` / `sync_upstream.py` / `track_upstream.py` / `SYNCLOG.md` / 上游快照许可证 | 治理同步链：manifest 新增 `pin_type`/`license_files` 并禁止 exclude 剔除 LICENSE，恢复 7 个来源的 `LICENSE` 与 watermark 的 `THIRD_PARTY_NOTICES.md` 并更新指纹；`sync_upstream.py` 移除第三方镜像与 release EXE 死代码，改流式解包、同卷原子替换、指纹判定本地完整性，子树同步加未认证配额预检与并发逐 blob 校验，`--check` 新增 `--only`/`--fail-on-stale` 且 `--force` 不再造成假 stale；`track_upstream.py` 子树改比 tree SHA、远端不可达判异常并纳入许可证锚点；契约纳入 README 链接/锚点与 manifest 治理校验，链接下限 575→1500 |
| 2026-12-28 | `SKILL.md` / `README.md` / `check_self_authored_contract.py` / `SYNCLOG.md` | 修复 SKILL.md frontmatter（首行被编辑器改写为 `***`、description 折叠缩进丢失、收尾 `---` 变长横线，恢复为可解析结构并补回 `license: MIT`）；仓库收敛为根目录唯一 README（`skills/pywebview/` 内不再含 README，本地与仓库根同内容）；自研契约把 README 移出本地链接检查（其链接按仓库树书写），仍保留在防覆盖清单 |
| 2026-12-28 | `源码解读/03` / `官方案例解读/04` / `SKILL.md` / `sync_upstream.py` / `track_upstream.py` / `check_self_authored_contract.py` / `manifest.json` / `README.md` / `.gitignore` | 回流 WebView2 运行经验：诊断表补 4 行（159 白屏条件 `--no-sandbox`、私有模式关窗删目录异常、JS 回调同步建窗死锁、复用旧壳页面级 CDP 握手）；04 补 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 与 `--remote-allow-origins` 收敛口径；阶段 7 沉淀 token + host 白名单 + 最小 CDP 暴露面三件套；指纹改全文件 SHA-256 并由 track 复用唯一实现，补齐全部 10 源指纹；自研契约新增相对链接断链/越界、外部技能引用与本机路径检查（下限 575 条）；同步器支持快照缺失时补拉与非 Windows 保留备份；README 补开源首次同步说明，LICENSE 纳入自研资产 |
| 2026-12-28 | `sync_upstream.py` / `track_upstream.py` / `check_self_authored_contract.py` / `SKILL.md` / `README.md` / `manifest.json` / `SYNCLOG.md` / `源码解读/03,05` / `官方案例解读/01` | 移除除上游同步机制外的全部自研脚本与模板；三份同步机制脚本迁至根目录并修正 `SKILL_ROOT`、运行命令与自研资产防覆盖清单；全量更新引用与诊断/质检口径 |
| 2026-12-26 | `SKILL.md` / `references/01` / `scripts/check_self_authored_contract.py` / `scripts/track_upstream.py` | 补「复用旧壳的 CDP 握手判据」（页面级求值与不叠加双壳）；新增自研文件防覆盖契约并串入 `track_upstream.py` 第 4 线；解读文档复核随每次 sync 在 SYNCLOG 记录 |
| 2026-12-21 | `SKILL.md` / `examples/解读/08,09` | 清除过程痕迹（时点标注/实测标签/PASS 叙事）与重复实证小结；08 补 CDP host 绑定坑与 Origin 两套方案、09 新增内置 Playwright 自指自动化 |
| 2026-12-15 | `SKILL.md` / `CODEMAP.md` / `README.md` / `references/01-04,06-07` / `scripts/pywebview_capability_probe.py` | 校正托盘进程写法、HWND 取法、求值互等的版本定性；就近补入形态裁剪、首帧遮罩、投递纪律、原生外壳与构建隔离；阶段编排、诊断表与探针同步扩充；四项端到端实测通过 |
| 2026-12-29 | `源码解读/04` / `源码解读/README.md` / `源码解读/测试专题解析/README.md` / `源码解读/01` / `源码解读/API专题解析/README.md` / `10` / `11` / `SKILL.md` / `官方案例解读/04` | 文档位置与术语审查：13-官方文档运用指南 由 API专题解析/ 迁至源码解读根目录，更名 04-WebView2与AndroidWebView官方文档运用指南（与 01/02/03 并列总纲层，API专题解析回归 01-12 纯源码专题）；全库“官方文档”去歧义（专指微软 WebView2 / Android WebView 厂商文档）；补 测试专题解析/README.md 索引（00-18 全列）；18 篇引言外链 GitHub 改本地相对链接 |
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
| 2026-12-29 | pywebview-react-boilerplate | scope 裁剪（仅留 pywebview 相关代码） | 355d5598ab18 | 14 文件（原 21） |
| 2026-12-29 | stellarhub | scope 裁剪（仅留 pywebview 相关代码） | 539ff2ef459c | 196 文件（原 843） |
| 2026-12-29 | watermark-remover-ai | scope 裁剪（仅留 pywebview 相关代码） | 127108a5bff1 | 21 文件（原 99） |
| 2026-12-29 | autorewarder | scope 裁剪（仅留 pywebview 相关代码） | e2bd993ecd14 | 22 文件（原 81） |
| 2026-12-29 | KLinePlayground | scope 裁剪（仅留 pywebview 相关代码） | 6b2166d4be20 | 18 文件（原 33） |
| 2026-12-29 | littodoo | scope 裁剪（仅留 pywebview 相关代码） | bcd646a93a7a | 16 文件（原 30） |
| 2026-12-29 | pywebview-mcp | scope 裁剪（仅留 pywebview 相关代码） | 0da11a2671da | 21 文件（不变） |
| 2026-12-29 | webview2-docs | subtree/tree-api | 0376a3762133 | 337 文件 |
| 2026-12-31 | pywebview-core | tarball | f269094288db | 259 文件 |
| 2027-01-02 | pywebview-core | tarball | 02afe141f7c9 | 259 文件 |
