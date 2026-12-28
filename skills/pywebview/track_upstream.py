#!/usr/bin/env python3
"""pywebview 技能上游漂移检测（四线）。

用法:
    python track_upstream.py            # 报告状态
    python track_upstream.py --strict   # 任何漂移即 exit 1

四线:
  1. 远端最新 SHA vs manifest pinned_sha（信息性；--strict 时失败）
  2. 功能代码存在性锚点（webview/*.py 核心文件在）
  3. manifest 自洽性（pinned_sha 非空、snapshot_sha256 与本地指纹一致）
  4. 自研文件防覆盖契约（自研资产在位且未落入上游快照目录）
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent
MANIFEST = SKILL_ROOT / "manifest.json"


def latest_sha(repo: str, ref: str) -> str | None:
    patterns = [f"refs/heads/{ref}", f"refs/tags/{ref}^{{}}"]
    try:
        r = subprocess.run(
            ["git", "ls-remote", f"https://github.com/{repo}.git", *patterns],
            capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        for line in r.stdout.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] in patterns:
                return parts[0]
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def _fingerprint(local_dir: Path, exclude_globs: tuple[str, ...] = ()) -> str:
    """计算快照指纹：唯一实现在 sync_upstream._snapshot_fingerprint（全文件 SHA-256）。

    两处各写一份哈希极易在截断长度/排序口径上漂移，这里只做转发；发布 EXE 由
    release 块的 release_sha256 独立管理，按 exe_glob 排除。
    """
    from sync_upstream import _snapshot_fingerprint
    return _snapshot_fingerprint(local_dir, exclude_globs)


def track() -> bool:
    cfg = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    all_ok = True

    print("=== Line 1: Remote drift ===")
    for src in cfg["sources"]:
        pinned = src.get("pinned_sha", "")
        remote = latest_sha(src["repo"], src["ref"])
        if remote is None:
            print(f"  [?] {src['id']}: cannot reach GitHub, skipping")
            continue
        if remote == pinned:
            print(f"  [OK] {src['id']}: no drift ({pinned[:12]})")
        else:
            print(f"  [!] {src['id']}: remote {remote[:12]} != pinned {pinned[:12]} (sync needed)")
            all_ok = False

    print("\n=== Line 2: Functional code anchors ===")
    anchors = {
        "pywebview-core": [
            "pywebview/webview/__init__.py",
            "pywebview/webview/js/api.js",
            "pywebview/webview/platforms/edgechromium.py",
            "pywebview/webview/window.py",
        ],
        "pywebview-react-boilerplate": [
            "开源社区案例/pywebview-react-boilerplate/src/index.py",
            "开源社区案例/pywebview-react-boilerplate/src/hooks/pythonBridge.js",
            "开源社区案例/pywebview-react-boilerplate/vite.config.js",
        ],
        "stellarhub": [
            "开源社区案例/StellarHub/stellarhub/app.py",
            "开源社区案例/StellarHub/stellarhub/jssender.py",
            "开源社区案例/StellarHub/stellarhub/ui/js/core.js",
        ],
        "watermark-remover-ai": [
            "开源社区案例/WatermarkRemover-AI/remwmgui.py",
            "开源社区案例/WatermarkRemover-AI/ui/index.html",
            "开源社区案例/WatermarkRemover-AI/requirements.txt",
        ],
        "autorewarder": [
            "开源社区案例/AutoRewarder/AutoRewarder.py",
            "开源社区案例/AutoRewarder/src/api.py",
            "开源社区案例/AutoRewarder/requirements.txt",
        ],
        "KLinePlayground": [
            "开源社区案例/KLinePlayground/webview_app/main_pywebview.py",
            "开源社区案例/KLinePlayground/backend/app_enhanced.py",
            "开源社区案例/KLinePlayground/installer_source/setup.py",
            "开源社区案例/KLinePlayground/requirements.txt",
        ],
        "littodoo": [
            "开源社区案例/littodoo/windows/todo.py",
            "开源社区案例/littodoo/windows/windows_integration.py",
            "开源社区案例/littodoo/windows/requirements-windows.txt",
        ],
        "pywebview-mcp": [
            "开源社区案例/pywebview-mcp/pywebview_mcp/server.py",
            "开源社区案例/pywebview-mcp/pywebview_mcp/bridge.py",
            "开源社区案例/pywebview-mcp/pywebview_mcp/launch.py",
            "开源社区案例/pywebview-mcp/pyproject.toml",
        ],
    }
    for src in cfg["sources"]:
        sid = src["id"]
        for rel in anchors.get(sid, []):
            path = SKILL_ROOT / rel
            if path.is_file():
                print(f"  [OK] {rel} ({path.stat().st_size} B)")
            else:
                print(f"  [MISS] {rel}")
                all_ok = False

    print("\n=== Line 3: manifest self-consistency ===")
    for src in cfg["sources"]:
        sid = src["id"]
        pinned = src.get("pinned_sha", "")
        snap = src.get("snapshot_sha256", "")
        if not pinned:
            print(f"  [MISS] {sid}: pinned_sha is empty")
            all_ok = False
            continue
        local_dir = SKILL_ROOT / src["local_dir"]
        if not local_dir.is_dir():
            print(f"  [MISS] {sid}: local_dir not found")
            all_ok = False
            continue
        if snap:
            exe_glob = src.get("release", {}).get("exe_glob", "")
            actual = _fingerprint(local_dir, (exe_glob,) if exe_glob else ())
            if actual == snap:
                print(f"  [OK] {sid}: snapshot fingerprint matches")
            else:
                print(f"  [!] {sid}: local modified (fingerprint mismatch)")
                all_ok = False
        else:
            print(f"  [MISS] {sid}: no snapshot_sha256 (run sync_upstream.py to initialize)")
            all_ok = False

    print("\n=== Line 4: self-authored file contract ===")
    from check_self_authored_contract import main as check_self_authored
    if check_self_authored(["--strict"]) != 0:
        all_ok = False

    print()
    if all_ok:
        print("All clear, no drift detected.")
    else:
        print("Drift or anomalies found. Run sync_upstream.py to fix.")
    return all_ok


if __name__ == "__main__":
    strict = "--strict" in sys.argv
    ok = track()
    if strict and not ok:
        sys.exit(1)
