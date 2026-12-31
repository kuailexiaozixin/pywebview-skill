# 源码解读 · 技能工程专题解析

> 本技能自身工程机制专题：上游同步保障与自研保护，围绕 [`manifest.json`](../../manifest.json)、[`sync_upstream.py`](../../sync_upstream.py)、[`track_upstream.py`](../../track_upstream.py) 与 [`check_self_authored_contract.py`](../../check_self_authored_contract.py) 展开。

从 [同步通道与 manifest](01-同步通道与manifest.md) 入手，理解 tarball 与子树两条通道、manifest 的 `sources`/`exclude`/`scope` 分工及 `snapshot_sha256` 指纹口径；要判断某个社区案例文件为何被保留或裁掉时读 [scope 白名单与 keep 维护](02-scope白名单与keep维护.md)，明确内容正则与 `keep`/`keep_globs` 的选入权语义及死项风险；要定位漂移或新增自研目录时读 [track 五线与自研契约](03-track五线与自研契约.md)，按五线判据区分远端更新、源码缺失、指纹失配、自研覆盖与白名单失效，并同步维护 `SELF_AUTHORED` 与 `MARKDOWN_ROOTS`。维护后运行 `python check_self_authored_contract.py` 校验链接与自研边界。
