# 上游同步保障：scope 白名单与 keep 维护

> 技能工程专题之二：`apply_scope` 的白名单判据、`keep`/`keep_globs` 语义与死项风险。实现见 [`sync_upstream.py`](../../sync_upstream.py) 的 `apply_scope`，配置见 [`manifest.json`](../../manifest.json) 的 `scope`。系列索引见 [README](README.md)。

## 白名单保留的三条判据

社区案例多为仓库中的子目录，整仓拉下会带入大量与 pywebview 无关的代码。`apply_scope(stage, scope)` 逐文件判定，命中任一条即保留：文本文件（扩展名在 `SCOPE_TEXT_EXTS` 且大小不超过 `SCOPE_MAX_SCAN_BYTES`）内容匹配 `SCOPE_CONTENT_RE`（`webview|pywebview|js_api|create_window|evaluate_js|js_bridge|window\.pywebview|chrome\.webview`，忽略大小写）；路径精确命中 `scope.keep`；路径匹配 `scope.keep_globs` 的 fnmatch 模式。二进制与超长文本不参与内容匹配。

这与按 source 生效的 `exclude` 黑名单构成两层过滤：先按 `exclude` 剔除 VCS/CI/媒体等噪声，再对社区案例按 `scope` 选出与 pywebview 集成相关的文件。社区案例的条目因此不是整仓镜像，而是围绕集成面的策展快照。

## keep 的语义与死项风险

`keep` 与 `keep_globs` 用于保留「解读文档引用、但自身不含上述关键词」的文件（如构建脚本、配置、示例资源）。其含义是**保留选入权，不冻结内容**：每次同步仍从上游 tarball 取最新字节覆盖，只有命中保留规则的文件才不会被裁掉。

风险在于上游删除或改名某个 keep 文件后，新 tarball 中该路径不存在，文件从快照消失、keep 条目变成死项，解读文档的语义化链接随之断链。[`track_upstream.py`](../../track_upstream.py) 第 5 线逐条核验 `keep`/`keep_globs` 在当前快照中是否有实际文件命中，以此在漂移检测阶段报警，而不是等文档链接检查才发现。维护解读文档时若新增引用了不含关键词的文件，应同步补入 `scope.keep`，再跑 `track_upstream.py` 与自研契约确认。

同步通道与 manifest 见 [01-同步通道与manifest](01-同步通道与manifest.md)，五线检测与契约见 [03-track五线与自研契约](03-track五线与自研契约.md)。
