# pywebview

pywebview 桌面 WebView 应用的工程参考技能：把上游源码与真实示例编成可用参考，让 Agent 能查 API 行为与异常根因、参考示例架构、按 SOP 从需求走到可分发。

## 安装与首次准备

要求：Python 3.10+（三份同步脚本仅用标准库）、Git（同步与漂移检测）、可访问 GitHub 的网络；运行技能里的 pywebview 应用时另需目标平台 WebView 运行时与对应 extras。

```bash
# 方式一：通过技能登记仓库安装
gh skill install kuailexiaozixin/pywebview-skill

# 方式二：从源码克隆
git clone https://github.com/kuailexiaozixin/pywebview-skill.git
cd pywebview-skill
```

本仓库只分发自研编排内容；上游代码快照与官方一手文档（`pywebview/`、`docs/`、`开源社区案例/*/`）不进 Git，首次使用或快照缺失时运行同步脚本按 [`manifest.json`](manifest.json) 在本地补全：

```bash
python sync_upstream.py             # 拉取全部缺失/有更新的来源，并回写指纹与 SYNCLOG
python track_upstream.py            # 只读：四线漂移检测（远端 SHA / 锚点 / 指纹 / 自研契约）
python check_self_authored_contract.py  # 只读：自研资产、相对链接、独立性契约
python sync_upstream.py --check     # 只读：报告各来源是否有新提交或本地缺失
```

[`manifest.json`](manifest.json) 管理多个来源与各自的排除规则；[`track_upstream.py`](track_upstream.py) 做漂移检测并调用 [`check_self_authored_contract.py`](check_self_authored_contract.py) 第 4 线；[`SYNCLOG.md`](SYNCLOG.md) 记录每次同步。手工策展的 `开源社区案例/PPX` 不登记同步、随仓库分发。快照指纹覆盖每个文件的全量 SHA-256（见 `sync_upstream.py:_snapshot_fingerprint`），快照由台账管理，勿手工改动。同步会回写 `manifest.json` 与 `SYNCLOG.md`，再次同步前先提交这两个文件，或显式加 `--allow-dirty`（默认守卫会拒绝在脏工作区覆盖快照）。

## 随附资源

安装完成后，Agent 从 [`SKILL.md`](SKILL.md) 进入，按问题类型查对应资源：

- **[`SKILL.md`](SKILL.md)** — 唯一入口：上游同步机制、查阅入口与使用工作流 SOP。
- **`源码解读/`** — 上游 `pywebview/webview/` 源码解读，按功能专题分篇（模块地图与行为路由、平台后端、不变式与诊断表、数据流与跨语言桥接、测试断言），详见 [源码解读 README](源码解读/README.md)。
- **`官方案例解读/`** — 官方 `examples/` 最小示例按功能专题分 8 篇解读（桥接与求值、窗口生命周期、窗口几何与视觉控制、内容与 DOM、原生系统与交互能力、进程内 CDP 调用、打包与冻结、服务与完整项目），详见 [官方案例解读 README](官方案例解读/README.md)。
- **`开源社区案例/开源社区案例解读/`** — 社区案例按功能专题组织的机制级深度解读。
- **`docs/Microsoft Edge WebView2 Runtime/` 与 `pywebview/docs/`** — 随附的官方一手文档，由 [`SKILL.md`](SKILL.md) 工作流按主题直接导航。
- **根目录同步机制脚本** — [`sync_upstream.py`](sync_upstream.py)（同步执行器）、[`track_upstream.py`](track_upstream.py)（四线漂移检测）、[`check_self_authored_contract.py`](check_self_authored_contract.py)（自研文件防覆盖契约）。本技能不含项目脚手架、UI 验证或自动化脚本。
- **[`manifest.json`](manifest.json) / [`SYNCLOG.md`](SYNCLOG.md)** — 同步台账与日志。

## 许可

本技能自研的编排与解读内容（三个解读目录、`SKILL.md`、`README.md`、同步脚本）为 **MIT**，见 [`LICENSE`](LICENSE)。同步到本地的上游快照保留各自许可证：**pywebview 为 BSD-3-Clause**（上游 `pyproject.toml` classifier 与源仓库一致），各社区案例与 Microsoft / Chromium 官方文档按其各自原许可，不在本仓库重新授权。
