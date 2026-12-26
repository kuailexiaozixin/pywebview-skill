#!/usr/bin/env python3
"""pywebview 技能上游漂移检测（四线）。

用法:
    python scripts/track_upstream.py            # 报告状态
    python scripts/track_upstream.py --strict   # 任何漂移即 exit 1

四线:
  1. 远端最新 SHA vs manifest pinned_sha（信息性；--strict 时失败）
  2. 功能代码存在性锚点（webview/*.py 核心文件在）
  3. manifest 自洽性（pinned_sha 非空、snapshot_sha256 与本地指纹一致）
  4. 自研文件防覆盖契约（自研资产在位且未落入上游快照目录）
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import subprocess
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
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
    """对 local_dir 下所有文件计算 SHA-256 指纹。

    必须与 sync_upstream._snapshot_fingerprint 口径一致：发布 EXE 由 release 块的
    release_sha256 独立管理，版本随新发布变化，算进源码快照指纹会导致 EXE 更新后
    指纹失配、误报「本地被改」。故按 exe_glob 排除。
    """
    h = hashlib.sha256()
    for p in sorted(local_dir.rglob("*")):
        if p.is_file():
            if exclude_globs and any(fnmatch.fnmatch(p.name, g) for g in exclude_globs):
                continue
            rel = p.relative_to(local_dir).as_posix()
            h.update(rel.encode())
            h.update(p.read_bytes()[:1024])
    return h.hexdigest()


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
            "examples/pywebview-react-boilerplate/src/index.py",
            "examples/pywebview-react-boilerplate/src/hooks/pythonBridge.js",
            "examples/pywebview-react-boilerplate/vite.config.js",
        ],
        "stellarhub": [
            "examples/StellarHub/stellarhub/app.py",
            "examples/StellarHub/stellarhub/jssender.py",
            "examples/StellarHub/stellarhub/ui/js/core.js",
        ],
        "watermark-remover-ai": [
            "examples/WatermarkRemover-AI/remwmgui.py",
            "examples/WatermarkRemover-AI/ui/index.html",
            "examples/WatermarkRemover-AI/requirements.txt",
        ],
        "autorewarder": [
            "examples/AutoRewarder/AutoRewarder.py",
            "examples/AutoRewarder/src/api.py",
            "examples/AutoRewarder/requirements.txt",
        ],
        "KLinePlayground": [
            "examples/KLinePlayground/webview_app/main_pywebview.py",
            "examples/KLinePlayground/backend/app_enhanced.py",
            "examples/KLinePlayground/installer_source/setup.py",
            "examples/KLinePlayground/requirements.txt",
        ],
        "littodoo": [
            "examples/littodoo/windows/todo.py",
            "examples/littodoo/windows/windows_integration.py",
            "examples/littodoo/windows/requirements-windows.txt",
        ],
        "pywebview-mcp": [
            "examples/pywebview-mcp/pywebview_mcp/server.py",
            "examples/pywebview-mcp/pywebview_mcp/bridge.py",
            "examples/pywebview-mcp/pywebview_mcp/launch.py",
            "examples/pywebview-mcp/pyproject.toml",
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
            print(f"  [?] {sid}: no snapshot_sha256 (normal before first sync)")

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
