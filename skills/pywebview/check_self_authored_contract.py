#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_self_authored_contract.py —— 自研文件防覆盖契约（离线、只读、零依赖）。

把 SKILL.md「上游同步机制」中的自研清单变成可执行红线：
  - 自研编排文件（含 LICENSE）、三个解读目录、根目录三份同步机制脚本全部在位；
  - 上述自研路径不得落入 manifest.json 登记的任一上游快照 local_dir（防 sync 覆盖）；
  - 上游功能代码锚点仍在（与 track_upstream.py 第 2 线一致）；
  - 自研文档内的相对链接（含图片）必须真实可达且不得越出技能目录；
  - 自研文档不得引用外部技能/本机绝对路径，保证可独立分发。

用法：
  python check_self_authored_contract.py
  python check_self_authored_contract.py --strict   # 违例即 exit 1（默认同样）

退出码：0 = 全过；1 = 契约违例；2 = 环境/用法错误。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

SKILL_ROOT = Path(__file__).resolve().parent
MANIFEST = SKILL_ROOT / "manifest.json"

SELF_AUTHORED = [
    "LICENSE",
    "SKILL.md",
    "README.md",
    "manifest.json",
    "SYNCLOG.md",
    "开源社区案例/开源社区案例解读/",
    "官方案例解读/",
    "源码解读/",
    "专题研究/",
    "sync_upstream.py",
    "track_upstream.py",
    "check_self_authored_contract.py",
]

UPSTREAM_ANCHORS = [
    "pywebview/webview/__init__.py",
    "pywebview/webview/js/api.js",
    "pywebview/webview/platforms/edgechromium.py",
    "pywebview/webview/window.py",
]

# README.md 是仓库根层文件：其相对链接按仓库树（skills/pywebview/…）书写，
# 与本地 root-level 结构不同，不参与本地链接/独立性检查；仍在 SELF_AUTHORED 保护清单内。
MARKDOWN_ROOTS = [
    "SKILL.md",
    "源码解读",
    "专题研究",
    "官方案例解读",
    "开源社区案例/开源社区案例解读",
]

# 相对链接数量下限：防止误删解读目录或批量移除链接后契约仍「通过」
MIN_RELATIVE_LINKS = 575

# 自研文档不得出现的外部技能/本机环境专属字样（用拼接避免脚本自身命中）
_EXTERNAL_NAMES = (
    "fast" + "html",
    "tax-" + "analysis-skill",
    "hermes-" + "desktop",
    "tkinter-" + "desktop",
    "WPS" + r"\s*灵犀",
)
_EXTERNAL_RE = re.compile("|".join(_EXTERNAL_NAMES), re.I)
_ABS_PATH_RE = re.compile(r"(?:[A-Za-z]:\\|/Users/|/home/|/mnt/)")

_FENCE_RE = re.compile(r"```.*?```", re.S)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def _under(rel: str, prefix: str) -> bool:
    p = PurePosixPath(rel)
    q = PurePosixPath(prefix)
    return p == q or q in p.parents


def _markdown_files() -> list[Path]:
    files: list[Path] = []
    for rel in MARKDOWN_ROOTS:
        p = SKILL_ROOT / rel
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            files.extend(sorted(p.rglob("*.md")))
    return files


def _strip_non_content(text: str) -> str:
    """去掉代码块、行内代码与 HTML 注释，避免把示例代码误判成链接。"""
    text = _FENCE_RE.sub("", text)
    text = _INLINE_CODE_RE.sub("", text)
    return _HTML_COMMENT_RE.sub("", text)


def check_relative_links() -> tuple[int, list[str]]:
    """检查自研文档相对链接（含图片）：无断链、不越出技能根目录。"""
    total = 0
    bad: list[str] = []
    for f in _markdown_files():
        rel_file = f.relative_to(SKILL_ROOT).as_posix()
        text = _strip_non_content(f.read_text(encoding="utf-8"))
        for m in _LINK_RE.finditer(text):
            raw = m.group(1).strip()
            if not raw:
                continue
            if raw.startswith("<") and ">" in raw:
                target = raw[1:raw.index(">")]
            else:
                target = raw.split()[0]
            low = target.lower()
            if not target or target.startswith("#") or low.startswith(
                ("http://", "https://", "mailto:", "tel:", "data:")
            ):
                continue
            target = target.split("#", 1)[0].split("?", 1)[0]
            if not target:
                continue
            total += 1
            resolved = (f.parent / unquote(target)).resolve()
            try:
                resolved.relative_to(SKILL_ROOT)
            except ValueError:
                bad.append(f"相对链接越出技能目录：{rel_file} -> {target}")
                continue
            if not resolved.exists():
                bad.append(f"相对链接断链：{rel_file} -> {target}")
    return total, bad


def check_independence() -> list[str]:
    """自研文档不得引用外部技能名或本机绝对路径。"""
    bad: list[str] = []
    for f in _markdown_files():
        rel_file = f.relative_to(SKILL_ROOT).as_posix()
        text = f.read_text(encoding="utf-8")
        if _EXTERNAL_RE.search(text):
            bad.append(f"自研文档引用外部技能/环境专属字样：{rel_file}")
        if _ABS_PATH_RE.search(text):
            bad.append(f"自研文档含本机绝对路径：{rel_file}")
    return bad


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

    links_total, link_bad = check_relative_links()
    bad.extend(link_bad)
    if links_total < MIN_RELATIVE_LINKS:
        bad.append(f"相对链接数量异常减少：{links_total} < 下限 {MIN_RELATIVE_LINKS}")
    bad.extend(check_independence())

    if bad:
        for line in bad:
            print("[FAIL] " + line)
        print(f"[FAIL] 自研契约违例 {len(bad)} 处（相对链接 {links_total} 条，断链 {len(link_bad)} 条）")
        return 1
    print(f"[PASS] 自研契约通过：{len(SELF_AUTHORED)} 项自研资产在位且未落入上游目录；"
          f"相对链接 {links_total} 条，真实断链 0，无外部技能引用")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
