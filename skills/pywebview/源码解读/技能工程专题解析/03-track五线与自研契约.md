# 上游同步保障：track 五线与自研契约

> 技能工程专题之三：漂移检测五线与自研文件防覆盖契约。实现见 [`track_upstream.py`](../../track_upstream.py) 与 [`check_self_authored_contract.py`](../../check_self_authored_contract.py)。系列索引见 [README](README.md)。

## 五线漂移检测

`track_upstream.py` 按五条独立判据输出状态，`--strict` 时任一漂移即失败：

第一线比对远端最新 SHA 与 `manifest.json` 的 `pinned_sha`，信息性提示上游是否出现新提交；第二线核验功能代码存在性锚点，按 source 检查关键文件（`pywebview/webview/__init__.py`、`window.py`、`platforms/edgechromium.py`，以及各社区案例的入口与桥接文件）是否仍在位；第三线检查 manifest 自洽，包括 `pinned_sha` 非空与本地快照指纹 `snapshot_sha256` 一致，其中发布 EXE 按 `release.exe_glob` 排除在源码指纹之外；第四线执行自研文件防覆盖契约；第五线核验 `scope.keep`/`keep_globs` 在当前快照中确有文件命中，防止死项与断链。

五线把「远端更新」「源码缺失」「指纹失配」「自研被覆盖」「白名单失效」分开报告，诊断时可直接定位属于哪一类漂移，而不必重跑同步。

## 自研契约与链接检查

`check_self_authored_contract.py` 把 [SKILL.md](../../SKILL.md) 的同步纪律变成可执行红线：`SELF_AUTHORED` 登记自研资产（含 `源码解读/`、`官方案例解读/`、`开源社区案例/开源社区案例解读/` 等目录），要求全部在位且不落入任何上游 `local_dir`（防同步覆盖）；`MARKDOWN_ROOTS` 圈定自研文档范围，逐一解析相对链接，拒绝越出技能目录、断链及指向外部技能或本机绝对路径的引用。

新增自研目录或文档时，必须同步更新 `SELF_AUTHORED` 与 `MARKDOWN_ROOTS`，并在 `SKILL.md` 的对应阶段建立语义化入口；否则新目录既不受防覆盖保护，也不参与链接检查。同步通道见 [01-同步通道与manifest](01-同步通道与manifest.md)，白名单维护见 [02-scope白名单与keep维护](02-scope白名单与keep维护.md)。
