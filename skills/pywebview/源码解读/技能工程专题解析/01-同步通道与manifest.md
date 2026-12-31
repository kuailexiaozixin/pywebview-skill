# 上游同步保障：通道与 manifest

> 技能工程专题之一：上游快照通道、[`manifest.json`](../../manifest.json) 字段与裁剪规则。系列索引见 [README](README.md)。脚本本体是 [`sync_upstream.py`](../../sync_upstream.py)、[`track_upstream.py`](../../track_upstream.py) 与 [`check_self_authored_contract.py`](../../check_self_authored_contract.py)。

## 两条同步通道

`sync_upstream.py` 按 source 是否带 `subpath` 分流：常规源（`pywebview-core` 与各社区案例）经 `git ls-remote` 取最新 commit、`_download_tarball` 下载 codeload 归档、`_extract_tarball` 解包到临时 stage；子树源（`webview2-docs`、`android-webview-docs`）走 `sync_subtree` 三段式，仅取 `git/trees/<ref>:<subpath>?recursive=1` 的 blob 清单与 SHA、内存裁剪后逐 blob 拉取并按 `_git_blob_sha` 校验。`latest_sha` 在 git 协议不可用时回退 GitHub API `commits/<ref>`，两者指向同一事实源。

`sync_one` 与 `sync_subtree` 在 `--check` 模式下检测到远端更新时统一返回 `stale`，汇总行以 `^` 标识；`up-to-date` 只表示远端与 `pinned_sha` 一致。同步成功后由 `commit_manifest` 写回 `pinned_sha`/`last_synced`/`snapshot_sha256`，`append_synclog` 追加记录。

## manifest 结构与职责分工

[`manifest.json`](../../manifest.json) 顶层只有 `exclude`、`sources`、`scope` 三组数据：`sources` 逐源登记 `id`、`local_dir`、`repo`、`ref`、`pinned_sha`、`last_synced`、`snapshot_sha256`（带 `release` 的源另记版本与校验值）；`exclude` 按 source id 给黑名单模式（`mandatory` 目录前缀、`media` 文件通配）；`scope` 只针对社区案例，定义白名单保留规则。三份官方文档中，`docs/Microsoft Edge WebView2 Runtime` 与 `docs/Android WebView` 是子树同步产物，`pywebview/docs/` 随 `pywebview-core` 快照同步，自研文档不复制其内容、只链接引用（见 [官方文档运用指南](../03-WebView2与AndroidWebView官方文档运用指南.md)）。

快照目录禁止手改；`snapshot_sha256` 由 `_snapshot_fingerprint` 计算，对发布 EXE 按 `release.exe_glob` 排除，使 EXE 版本更新不会误报源码漂移。工程改动一律落在自研目录（`SKILL.md`、`源码解读/`、`官方案例解读/`、`开源社区案例/开源社区案例解读/`、`专题研究/`），由自研契约保护。

## 与 pywebview 打包的边界

`pywebview/webview/__pyinstaller/hook-webview.py` 是上游自带的 PyInstaller hook：Windows 下以 `collect_data_files('webview', subdir='lib')` 收随包 DLL、`collect_dynamic_libs('webview')` 收动态库，所有平台再收 `webview/js` 注入脚本。该 hook 属于上游快照，冻结态排错见 [打包与冻结](../../官方案例解读/07-打包与冻结.md)，本技能的同步机制只负责保证其随快照完整落盘，不修改其内容。

裁剪与保持规则见 [02-scope白名单与keep维护](02-scope白名单与keep维护.md)，漂移检测与契约见 [03-track五线与自研契约](03-track五线与自研契约.md)。
