#!/usr/bin/env python3
"""pywebview 技能上游漂移检测（五线）。

用法:
    python track_upstream.py            # 报告状态（只读，信息性退出 0）
    python track_upstream.py --strict   # 任一线异常（含远端不可达）即 exit 1

五线:
  1. 远端 pin vs manifest pinned_sha（commit 源比 commit SHA；tree 源比子树 tree SHA）
  2. 功能代码/许可证存在性锚点
  3. manifest 自洽性（pinned_sha、local_dir、snapshot_sha256 全量指纹）
  4. 自研文件防覆盖契约
  5. scope keep/keep_globs 在位检查
"""
from __future__ import annotations

import argparse
import fnmatch

from sync_upstream import (
    SKILL_ROOT,
    _inject_github_token,
    _snapshot_fingerprint,
    load_manifest,
    remote_pin,
)


def track() -> bool:
    cfg = load_manifest()
    all_ok = True

    print("=== Line 1: Remote drift ===")
    for src in cfg["sources"]:
        sid = src["id"]
        pinned = src.get("pinned_sha", "")
        remote = remote_pin(src)
        if remote is None:
            print(f"  [?] {sid}: 无法获取远端 pin（网络/API 不可达），状态未知")
            all_ok = False
        elif remote == pinned:
            print(f"  [OK] {sid}: no drift ({pinned[:12]})")
        else:
            print(f"  [!] {sid}: remote {remote[:12]} != pinned {pinned[:12]} (sync needed)")
            all_ok = False

    print("\n=== Line 2: Functional code / license anchors ===")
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
        paths = list(anchors.get(sid, []))
        paths += [f"{src['local_dir'].rstrip('/')}/{rel}"
                  for rel in src.get("license_files", [])]
        for rel in paths:
            path = SKILL_ROOT / rel
            if path.is_file() and path.stat().st_size > 0:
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
            actual = _snapshot_fingerprint(local_dir)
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

    print("\n=== Line 5: scope keep entries present in snapshots ===")
    for src in cfg["sources"]:
        scope_entry = (cfg.get("scope") or {}).get(src["id"]) or {}
        keep = scope_entry.get("keep", []) or []
        keep_globs = scope_entry.get("keep_globs", []) or []
        if not keep and not keep_globs:
            continue
        local_dir = SKILL_ROOT / src["local_dir"]
        for rel in keep:
            p = local_dir / rel
            if p.is_file():
                print(f"  [OK] {src['id']}: keep {rel}")
            else:
                print(f"  [!] {src['id']}: keep 死项 {rel}（上游已删除/改名？更新 keep 或解读文档）")
                all_ok = False
        for g in keep_globs:
            hits = [p for p in local_dir.rglob("*") if p.is_file()
                    and fnmatch.fnmatch(p.relative_to(local_dir).as_posix(), g)]
            if hits:
                print(f"  [OK] {src['id']}: keep_glob {g} ({len(hits)} files)")
            else:
                print(f"  [!] {src['id']}: keep_glob 空命中 {g}（上游目录结构变更？）")
                all_ok = False

    print()
    if all_ok:
        print("All clear, no drift detected.")
    else:
        print("Drift or anomalies found. Run sync_upstream.py to fix.")
    return all_ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="pywebview 技能上游漂移检测（五线）")
    parser.add_argument("--strict", action="store_true",
                        help="任一线异常（含远端不可达）即 exit 1")
    args = parser.parse_args(argv)
    _inject_github_token()
    ok = track()
    return 0 if ok or not args.strict else 1


if __name__ == "__main__":
    raise SystemExit(main())
