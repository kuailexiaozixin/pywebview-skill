#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_self_authored_contract.py —— 自研文件防覆盖契约（离线、只读、零依赖）。

把 SKILL.md「上游同步机制」中的自研清单变成可执行红线：
  - 自研编排文件、开源社区案例/开源社区案例解读/、官方案例解读/、源码解读/、scripts 自研脚本、templates/ 全部在位；
  - 上述自研路径不得落入 manifest.json 登记的任一上游快照 local_dir（防 sync 覆盖）；
  - 上游功能代码锚点仍在（与 track_upstream.py 第 2 线一致）。

用法：
  python scripts/check_self_authored_contract.py
  python scripts/check_self_authored_contract.py --strict   # 违例即 exit 1（默认同样）

退出码：0 = 全过；1 = 自研文件缺失或被上游目录覆盖；2 = 环境/用法错误。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path, PurePosixPath

SKILL_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = SKILL_ROOT / "manifest.json"

SELF_AUTHORED = [
    "SKILL.md",
    "manifest.json",
    "SYNCLOG.md",
    "开源社区案例/开源社区案例解读/README.md",
    "官方案例解读/01-桥接与求值.md",
    "官方案例解读/02-窗口与生命周期.md",
    "官方案例解读/03-内容与DOM.md",
    "官方案例解读/04-原生与系统集成.md",
    "官方案例解读/05-打包与冻结.md",
    "官方案例解读/06-服务与完整项目.md",
    "源码解读/01-模块地图与行为路由.md",
    "源码解读/02-不变式与诊断表.md",
    "源码解读/03-数据流与interop.md",
    "源码解读/04-测试套件断言.md",
    "scripts/ui_window_verify.py",
    "scripts/ui_automate.py",
    "scripts/pywebview_capability_probe.py",
    "scripts/run_ui_verify.bat",
    "scripts/bootstrap_project.ps1",
    "scripts/track_upstream.py",
    "scripts/sync_upstream.py",
    "scripts/check_self_authored_contract.py",
    "templates/",
]

UPSTREAM_ANCHORS = [
    "pywebview/webview/__init__.py",
    "pywebview/webview/js/api.js",
    "pywebview/webview/platforms/edgechromium.py",
    "pywebview/webview/window.py",
]


def _under(rel: str, prefix: str) -> bool:
    p = PurePosixPath(rel)
    q = PurePosixPath(prefix)
    return p == q or q in p.parents


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="自研文件防覆盖契约")
    ap.add_argument("--strict", action="store_true", help="违例即非零退出（默认行为）")
    args = ap.parse_args(argv)

    if not MANIFEST.is_file():
        print("[FAIL] manifest.json 不存在", file=sys.stderr)
        return 2
    try:
        cfg = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"[FAIL] manifest.json 不可解析：{exc}", file=sys.stderr)
        return 2

    upstream_dirs = [str(s.get("local_dir", "")).strip().rstrip("/")
                     for s in cfg.get("sources", []) if s.get("local_dir")]
    bad: list[str] = []

    for rel in SELF_AUTHORED:
        path = SKILL_ROOT / rel
        if not path.exists():
            bad.append(f"自研文件缺失：{rel}")
            continue
        for ud in upstream_dirs:
            if _under(rel.rstrip("/"), ud):
                bad.append(f"自研文件落入上游快照目录（sync 会替换）：{rel} under {ud}")
                break

    for rel in UPSTREAM_ANCHORS:
        if not (SKILL_ROOT / rel).is_file():
            bad.append(f"上游功能代码锚点缺失：{rel}")

    if bad:
        for line in bad:
            print("[FAIL] " + line)
        print(f"[FAIL] 自研契约违例 {len(bad)} 处")
        return 1
    print(f"[PASS] 自研契约通过：{len(SELF_AUTHORED)} 项自研资产在位且未落入上游目录")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
