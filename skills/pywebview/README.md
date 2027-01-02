# pywebview

pywebview 桌面 WebView 应用的工程参考技能：把上游源码与真实示例编成可用参考，让 Agent 能查 API 行为与异常根因、参考示例架构、按 SOP 从需求走到可分发。

## 安装

```bash
gh skill install kuailexiaozixin/pywebview-skill
```

技能内容位于 [`skills/pywebview/`](skills/pywebview/)，入口是其 [`SKILL.md`](skills/pywebview/SKILL.md)。

## 首次使用必做：补全上游快照（并明确版本基准）

本仓库**只分发自研编排内容**，不含上游快照（`pywebview/` 库源码、`docs/` WebView2 与 Android WebView 官方文档、`开源社区案例/` 各社区项目）——它们体量大且随上游更新，由同步机制在用户端按 [`manifest.json`](skills/pywebview/manifest.json) 台账补全。

> **版本基准＝仓库 commit，不是 PyPI 发行版**：本技能所有 API/行为描述以上游 `pywebview/` 的仓库源码（manifest 锁定的 `pinned_sha` 快照）为准，而非 PyPI 上的发行版本号。PyPI 最新版本落后仓库 master 约 90 个 commit，**不含**本文档记录的 WinUI3 后端、`JS_API_MAX_DEPTH`、JS 桥 token 校验等能力。安装/使用一律按仓库源码，不用 PyPI wheel。克隆后首次使用（或 Agent 执行本技能前）运行：

```bash
cd skills/pywebview
python sync_upstream.py             # 拉取全部缺失/有更新的来源，并回写指纹与 SYNCLOG
python track_upstream.py            # 只读：四线漂移检测（远端 SHA / 锚点 / 指纹 / 自研契约）
python check_self_authored_contract.py  # 只读：自研资产、相对链接、独立性契约
python sync_upstream.py --check     # 只读：报告各来源是否有新提交或本地缺失
```

**按仓库源码安装（非 PyPI）**：`sync_upstream.py` 补全 `pywebview/` 快照后，`pip install -e ./pywebview`（editable，Python ≥3.10）；extras 以仓库 `pyproject.toml` 的 `[project.optional-dependencies]` 全集为准（`[winui3]` 等仅仓库提供，PyPI 无）。`pyproject.toml` 用 `dynamic=["version"]` + `[tool.setuptools_scm]` 写 `webview/_version.py`，而快照是 tarball/无 `.git`，构建取不到版本——安装前须显式给 `SETUPTOOLS_SCM_PRETEND_VERSION`（值取 manifest `pinned_sha` 前缀，如 `SETUPTOOLS_SCM_PRETEND_VERSION=<pinned_sha前10位>`；Windows 为 `$env:SETUPTOOLS_SCM_PRETEND_VERSION`）。无本地快照时 `git clone https://github.com/r0x0r/pywebview` 后同样装法（clone 有 `.git`，可省略该变量）。

再次同步前先提交 `manifest.json` 与 `SYNCLOG.md`，或显式加 `--allow-dirty`（默认守卫会拒绝在脏工作区覆盖快照）。手工策展的 `开源社区案例/PPX` 不登记同步、随仓库分发。快照由台账管理，勿手工改动。

## 随附资源（按查阅入口定位）

安装完成后，Agent 从 [`SKILL.md`](skills/pywebview/SKILL.md) 进入，按问题类型查对应资源：

- **[`SKILL.md`](skills/pywebview/SKILL.md)** — 唯一入口：上游同步机制、速查表（现象 → 阶段 → 文档）、阶段 × 文档 × 判据总索引，以及从需求到可分发的工作流 SOP。
- **[`源码解读/`](skills/pywebview/源码解读/README.md)** — 上游 `pywebview/webview/` 源码解读（模块地图与行为路由、平台后端与原生能力接入、不变式与诊断表、数据流与跨语言桥接、测试套件断言）。
- **[`官方案例解读/`](skills/pywebview/官方案例解读/README.md)** — 官方 `examples/` 最小示例按功能专题分 10 篇解读（桥接与求值、窗口生命周期、窗口几何与视觉控制、内容与 DOM、原生对话框与数据、CDP 两条路线（进程内调用与远程调试端口）、打包与冻结、服务与就绪门、完整项目骨架、系统外壳与未封装能力）。
- **[`开源社区案例/开源社区案例解读/`](skills/pywebview/开源社区案例/开源社区案例解读/README.md)** — 社区真实项目（StellarHub、KLinePlayground 等）按功能主题组织的机制级深度解读；其中手工策展的 PPX 随仓库分发，其余来源由同步机制补全。
- **根目录三份同步机制脚本** — [`sync_upstream.py`](skills/pywebview/sync_upstream.py)（同步执行器）、[`track_upstream.py`](skills/pywebview/track_upstream.py)（四线漂移检测）、[`check_self_authored_contract.py`](skills/pywebview/check_self_authored_contract.py)（自研文件防覆盖契约）。本技能不含项目脚手架、UI 验证或自动化脚本。

## 许可

本技能自研的编排与解读内容（三个解读目录、`SKILL.md`、同步脚本）为 **MIT**，见 [`LICENSE`](LICENSE)。同步到用户本地的上游快照保留各自许可证：pywebview 为 BSD-3-Clause，各社区案例与 Microsoft / Chromium 官方文档按其各自原许可，不在本仓库重新授权。
