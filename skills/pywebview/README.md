# pywebview

pywebview 桌面 WebView 应用的工程参考技能：把上游源码与真实示例编成可用参考，让 Agent 能查 API 行为与异常根因、参考示例架构、按 SOP 从需求走到可分发。

## 安装

```bash
gh skill install kuailexiaozixin/pywebview-skill
```

## 首次使用必做：补全上游快照

本仓库**不含**上游代码快照（`pywebview/` 库源码、`examples/` 下各示例项目）——它们体量大且随上游更新，由同步机制在用户端按需补全。首次使用（或 Agent 执行本技能前）运行：

```bash
python scripts/track_upstream.py          # 只看状态，不写入
python scripts/sync_upstream.py --check   # 报告各来源是否有新提交
python scripts/sync_upstream.py           # 同步有更新的来源
```

`manifest.json` 管理多个来源与各自的排除规则；`track_upstream.py` 做三线漂移检测，`SYNCLOG.md` 记录每次同步。手工策展的 `examples/PPX` 不登记同步、随仓库分发。快照由台账管理，勿手工改动。

## 随附资源（按查阅入口定位）

安装完成后，Agent 从 `SKILL.md` 进入，按问题类型查对应资源：

- **`SKILL.md`** — 唯一入口：上游同步机制、查阅入口（写应用/排异常/理解架构/打包）与使用工作流 SOP（需求 → 后端 → 骨架 → js_api → 桥接 → 线程 → 安全 → 测试 → 打包分发 → 排障）。
- **`CODEMAP.md`** — 上游源码地图：模块路由、使用者诊断表（现象→不变式→根因）、数据流，以及 mini 示例路由表；查「某 API 行为在哪实现、为何异常」先翻它。
- **`examples/解读/`** — 示例解读文档集（原示例索引的内容已全部整合进来）：`README.md`（总索引 + 共性模式：按功能面索引、架构原则、线程模型、桥接 4 模式、健壮性、打包部署、配置/单实例/异常传播）+ 01–08 共 8 篇按项目分的机制级深度解读（每篇含架构、源码符号级机制链、设计原则、pywebview API 精解、可借鉴实践、局限批判）。
- **`references/`** — 自研专题文档（窗口与生命周期、JS-Python 桥接、DOM 与样式、原生交互、服务-窗口集成、窗口质检工具、PyInstaller 打包集成），覆盖窗口形态与 Region 裁剪、首帧遮罩、透明窗口版本坑与动态拖拽区、托盘两路径 / 任务栏 / 全局热键两方案选型、js_api 精细控制与求值版本坑、高频投递、打包运行时排障与构建隔离等主题，由 `SKILL.md` 语义化链接指向。
- **`scripts/`** — 同步执行器（`sync_upstream.py` / `track_upstream.py`）+ UI 验证/自动化/能力探针脚本 + 项目引导脚本。
- **`templates/`** — 唯一项目蓝图 `web-desktop-source/` + 后端专属模板 `backends/` + 启动引擎 `shared/launcher.py`。
- **`manifest.json` / `SYNCLOG.md`** — 同步台账与日志。

## 许可

见各随附来源的许可证；自研编排内容为 MIT。
