# pywebview

pywebview 桌面 WebView 应用的工程参考技能：把上游源码与真实示例编成可用参考，让 Agent 能查 API 行为与异常根因、参考示例架构、按 SOP 从需求走到可分发。

## 安装

```bash
gh skill install kuailexiaozixin/pywebview-skill
```

## 首次使用必做：补全上游快照

本仓库**不含**上游代码快照（`pywebview/` 库源码、`开源社区案例/` 下各案例项目）——它们体量大且随上游更新，由同步机制在用户端按需补全。首次使用（或 Agent 执行本技能前）运行：

```bash
python scripts/track_upstream.py          # 只看状态，不写入
python scripts/sync_upstream.py --check   # 报告各来源是否有新提交
python scripts/sync_upstream.py           # 同步有更新的来源
```

[`manifest.json`](manifest.json) 管理多个来源与各自的排除规则；[`track_upstream.py`](scripts/track_upstream.py) 做漂移检测，[`SYNCLOG.md`](SYNCLOG.md) 记录每次同步。手工策展的 `开源社区案例/PPX` 不登记同步、随仓库分发。快照由台账管理，勿手工改动。

## 随附资源

安装完成后，Agent 从 [`SKILL.md`](SKILL.md) 进入，按问题类型查对应资源：

- **[`SKILL.md`](SKILL.md)** — 唯一入口：上游同步机制、查阅入口与使用工作流 SOP。
- **`源码解读/`** — 上游源码的模块地图与路由、不变式与诊断表、数据流与跨语言桥接、测试与质检。
- **`官方案例解读/`** — 官方最小示例按功能主题分篇：桥接与求值、窗口与生命周期、内容与 DOM、原生与系统集成、打包与冻结、服务与完整项目。
- **`开源社区案例/开源社区案例解读/`** — 社区案例按功能专题组织的机制级深度解读。
- **`docs/Microsoft Edge WebView2 Runtime/` 与 `pywebview/docs/`** — 随附的官方一手文档，由 [`SKILL.md`](SKILL.md) 工作流按主题直接导航。
- **`scripts/`** — 同步执行器、UI 验证/自动化/能力探针脚本与项目引导脚本。
- **`templates/`** — 项目蓝图 `project-blueprints/`、后端专属模板 `backends/` 与启动引擎 [`shared/launcher.py`](templates/shared/launcher.py)。
- **[`manifest.json`](manifest.json) / [`SYNCLOG.md`](SYNCLOG.md)** — 同步台账与日志。

## 许可

见各随附来源的许可证；自研编排内容为 MIT。
