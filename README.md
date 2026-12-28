# pywebview

pywebview 桌面 WebView 应用的工程参考技能：把上游源码与真实示例编成可用参考，让 Agent 能查 API 行为与异常根因、参考示例架构、按 SOP 从需求走到可分发。

## 安装

```bash
gh skill install kuailexiaozixin/pywebview-skill
```

技能内容位于 [`skills/pywebview/`](skills/pywebview/)，入口是其 [`SKILL.md`](skills/pywebview/SKILL.md) 与 [`README.md`](skills/pywebview/README.md)。

## 首次使用必做：补全上游快照

本仓库**只分发自研编排内容**，不含上游快照（`pywebview/` 库源码、`docs/` WebView2 与 Android WebView 官方文档、`开源社区案例/` 各社区项目）——它们体量大且随上游更新，由同步机制在用户端按 [`manifest.json`](skills/pywebview/manifest.json) 台账补全。克隆后首次使用（或 Agent 执行本技能前）运行：

```bash
cd skills/pywebview
python sync_upstream.py             # 拉取全部缺失/有更新的来源，并回写指纹与 SYNCLOG
python track_upstream.py            # 只读：四线漂移检测（远端 SHA / 锚点 / 指纹 / 自研契约）
python check_self_authored_contract.py  # 只读：自研资产、相对链接、独立性契约
python sync_upstream.py --check     # 只读：报告各来源是否有新提交或本地缺失
```

再次同步前先提交 `manifest.json` 与 `SYNCLOG.md`，或显式加 `--allow-dirty`（默认守卫会拒绝在脏工作区覆盖快照）。手工策展的 `开源社区案例/PPX` 不登记同步、随仓库分发。快照由台账管理，勿手工改动。

## 随附资源（按查阅入口定位）

安装完成后，Agent 从 [`SKILL.md`](skills/pywebview/SKILL.md) 进入，按问题类型查对应资源：

- **[`SKILL.md`](skills/pywebview/SKILL.md)** — 唯一入口：上游同步机制、速查表（现象 → 阶段 → 文档）、阶段×文档×判据总索引，以及从需求到可分发的工作流 SOP。
- **[`源码解读/`](skills/pywebview/源码解读/README.md)** — 上游 `pywebview/webview/` 源码解读（模块地图与行为路由、平台后端与原生能力接入、不变式与诊断表、数据流与跨语言桥接、测试套件断言）。
- **[`官方案例解读/`](skills/pywebview/官方案例解读/README.md)** — 官方 `examples/` 最小示例按功能专题分 8 篇解读（桥接与求值、窗口生命周期、窗口几何与视觉控制、内容与 DOM、原生系统与交互能力、进程内 CDP 调用、打包与冻结、服务与完整项目）。
- **[`开源社区案例/开源社区案例解读/`](skills/pywebview/开源社区案例/开源社区案例解读/README.md)** — 社区真实项目（StellarHub、KLinePlayground 等）按功能主题组织的机制级深度解读；其中手工策展的 PPX 随仓库分发，其余来源由同步机制补全。
- **根目录三份同步机制脚本** — [`sync_upstream.py`](skills/pywebview/sync_upstream.py)（同步执行器）、[`track_upstream.py`](skills/pywebview/track_upstream.py)（四线漂移检测）、[`check_self_authored_contract.py`](skills/pywebview/check_self_authored_contract.py)（自研文件防覆盖契约）。本技能不含项目脚手架、UI 验证或自动化脚本。

## 许可

本技能自研的编排与解读内容（三个解读目录、`SKILL.md`、`README.md`、同步脚本）为 **MIT**，见 [`LICENSE`](LICENSE)。同步到用户本地的上游快照保留各自许可证：pywebview 为 BSD-3-Clause，各社区案例与 Microsoft / Chromium 官方文档按其各自原许可，不在本仓库重新授权。
