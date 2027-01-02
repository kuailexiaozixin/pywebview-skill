#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_self_authored_contract.py —— 自研文件防覆盖契约（离线、只读、零依赖）。

把 SKILL.md「上游同步机制」中的自研清单变成可执行红线：
  - 自研编排文件（含 LICENSE）、三个解读目录、根目录三份同步机制脚本全部在位；
  - 上述自研路径不得落入 manifest.json 登记的任一上游快照 local_dir（防 sync 覆盖）；
  - 上游功能代码锚点仍在（与 track_upstream.py 第 2 线一致）；
  - manifest 基本契约：id/local_dir 唯一且安全、pin_type 与 subpath 一致、
    哈希格式正确、任何 exclude 不得剔除 LICENSE；
  - 自研 Markdown（含 README.md）相对链接（含图片）无断链/越界，Markdown 锚点存在；
    README 的 skills/pywebview/... 仓库前缀按其技能根映射校验；
  - 自研文档不得引用外部技能/本机绝对路径，保证可独立分发。

用法：
  python check_self_authored_contract.py
  python check_self_authored_contract.py --strict   # 违例即 exit 1（默认同样）

退出码：0 = 全过；1 = 契约违例；2 = 环境/用法错误。
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

SKILL_ROOT = Path(__file__).resolve().parent
MANIFEST = SKILL_ROOT / "manifest.json"
README_REPO_PREFIX = "skills/pywebview/"

SELF_AUTHORED = [
    "LICENSE",
    "SKILL.md",
    "README.md",
    "manifest.json",
    "SYNCLOG.md",
    "开源社区案例/开源社区案例解读/",
    "官方案例解读/",
    "源码解读/",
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

MARKDOWN_ROOTS = [
    "SKILL.md",
    "README.md",
    "源码解读",
    "官方案例解读",
    "开源社区案例/开源社区案例解读",
]

# 相对链接数量下限：防止误删解读目录或批量移除链接后契约仍「通过」
# 当前基线 1551（含 README 12 条）
MIN_RELATIVE_LINKS = 1500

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
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")
_HTML_ANCHOR_RE = re.compile(r"""\b(?:id|name)=["']([^"']+)["']""", re.I)
_MD_LINK_TEXT_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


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


def _slugify(text: str) -> str:
    text = _MD_LINK_TEXT_RE.sub(r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("`", "").replace("*", "").replace("~", "")
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", "-", text)


def _markdown_anchors(text: str) -> set[str]:
    """提取 GitHub 风格标题 slug 与显式 HTML id/name 锚点（小写）。"""
    clean = _HTML_COMMENT_RE.sub("", _FENCE_RE.sub("", text))
    anchors: set[str] = set()
    for m in _HTML_ANCHOR_RE.finditer(clean):
        anchors.add(m.group(1).lower())
    for line in clean.splitlines():
        m = _HEADING_RE.match(line.strip())
        if not m:
            continue
        base = _slugify(m.group(1))
        if not base:
            continue
        slug, n = base, 1
        while slug in anchors:
            slug = f"{base}-{n}"
            n += 1
        anchors.add(slug)
    return anchors


def _link_candidates(f: Path, rel_file: str, target: str) -> list[Path]:
    candidates = [f.parent / target]
    if rel_file == "README.md" and target.startswith(README_REPO_PREFIX):
        rest = target[len(README_REPO_PREFIX):]
        candidates.append(SKILL_ROOT / rest if rest else SKILL_ROOT)
    return candidates


def check_relative_links() -> tuple[int, list[str]]:
    """检查自研文档相对链接（含图片）：无断链、不越界、Markdown 锚点存在。"""
    total = 0
    bad: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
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
            if not target or low.startswith(
                ("http://", "https://", "mailto:", "tel:", "data:")
            ):
                continue
            path_part, _, fragment = target.partition("#")
            path_part = path_part.split("?", 1)[0]
            fragment = unquote(fragment).strip().lower()
            total += 1
            if not path_part:
                resolved = f
            else:
                resolved = None
                inside_any = False
                for cand in _link_candidates(f, rel_file, unquote(path_part)):
                    cand_res = cand.resolve()
                    try:
                        cand_res.relative_to(SKILL_ROOT)
                    except ValueError:
                        continue
                    inside_any = True
                    if cand_res.exists():
                        resolved = cand_res
                        break
                if resolved is None:
                    if inside_any:
                        bad.append(f"相对链接断链：{rel_file} -> {target}")
                    else:
                        bad.append(f"相对链接越出技能目录：{rel_file} -> {target}")
                    continue
            if fragment and resolved.is_file() and resolved.suffix.lower() == ".md":
                if resolved not in anchor_cache:
                    anchor_cache[resolved] = _markdown_anchors(
                        resolved.read_text(encoding="utf-8"))
                if fragment not in anchor_cache[resolved]:
                    bad.append(f"相对链接锚点不存在：{rel_file} -> {target}")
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


def _safe_rel_path(value: object) -> bool:
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        return False
    p = PurePosixPath(value)
    return bool(p.parts) and not p.is_absolute() and ".." not in p.parts


def _is_license_pattern(pat: object) -> bool:
    norm = str(pat).replace("\\", "/").strip("/").lower()
    return bool(norm) and any(
        fnmatch.fnmatch(name, norm) for name in ("license", "pkg/license")
    )


def check_manifest(cfg: dict) -> list[str]:
    """校验 manifest 的结构与关键治理约束（离线）。"""
    bad: list[str] = []
    exclude = cfg.get("exclude") or {}
    if isinstance(exclude, dict):
        for sid, pats in exclude.items():
            if not isinstance(pats, dict):
                continue
            for group in ("mandatory", "media"):
                for pat in pats.get(group, []) or []:
                    if _is_license_pattern(pat):
                        bad.append(f"manifest.exclude.{sid}.{group} 不得剔除 LICENSE: {pat}")
    sources = cfg.get("sources")
    if not isinstance(sources, list) or not sources:
        bad.append("manifest.sources 缺失或为空")
        return bad

    ids: set[str] = set()
    dirs: set[str] = set()
    for idx, src in enumerate(sources):
        if not isinstance(src, dict):
            bad.append(f"manifest.sources[{idx}] 不是对象")
            continue
        sid = src.get("id")
        label = sid if isinstance(sid, str) and sid else f"sources[{idx}]"
        if not isinstance(sid, str) or not sid:
            bad.append(f"{label}: 缺少 id")
        elif sid in ids:
            bad.append(f"{label}: id 重复")
        else:
            ids.add(sid)
        local_dir = src.get("local_dir")
        if isinstance(local_dir, str) and _safe_rel_path(local_dir.rstrip("/")):
            key = local_dir.rstrip("/")
            if key in dirs:
                bad.append(f"{label}: local_dir 重复 ({key})")
            dirs.add(key)
        else:
            bad.append(f"{label}: local_dir 必须是不含 .. 的相对路径")
        if not isinstance(src.get("repo"), str) or "/" not in src.get("repo", ""):
            bad.append(f"{label}: repo 应为 owner/name")
        if not isinstance(src.get("ref"), str) or not src.get("ref"):
            bad.append(f"{label}: ref 缺失")
        pin_type = src.get("pin_type")
        expected_type = "tree" if src.get("subpath") else "commit"
        if pin_type not in ("commit", "tree"):
            bad.append(f"{label}: pin_type 必须为 commit 或 tree")
        elif pin_type != expected_type:
            bad.append(f"{label}: pin_type={pin_type} 与 subpath 不符（应为 {expected_type}）")
        subpath = src.get("subpath")
        if subpath is not None and not _safe_rel_path(subpath):
            bad.append(f"{label}: subpath 必须是不含 .. 的相对路径")
        if not _HEX40_RE.match(str(src.get("pinned_sha", ""))):
            bad.append(f"{label}: pinned_sha 应为 40 位小写十六进制")
        if not _HEX64_RE.match(str(src.get("snapshot_sha256", ""))):
            bad.append(f"{label}: snapshot_sha256 应为 64 位小写十六进制")
        lic = src.get("license_files", [])
        if not isinstance(lic, list) or any(not _safe_rel_path(p) for p in lic):
            bad.append(f"{label}: license_files 必须是安全相对路径列表")
    return bad


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="自研文件防覆盖契约")
    ap.add_argument("--strict", action="store_true", help="违例即非零退出（默认行为）")
    ap.parse_args(argv)

    if not MANIFEST.is_file():
        print("[FAIL] manifest.json 不存在", file=sys.stderr)
        return 2
    try:
        cfg = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        print(f"[FAIL] manifest.json 不可解析：{exc}", file=sys.stderr)
        return 2
    if not isinstance(cfg, dict):
        print("[FAIL] manifest.json 顶层应为对象", file=sys.stderr)
        return 2

    sources = cfg.get("sources")
    source_list = sources if isinstance(sources, list) else []
    upstream_dirs = [str(s.get("local_dir", "")).strip().rstrip("/")
                     for s in source_list
                     if isinstance(s, dict) and s.get("local_dir")]
    bad: list[str] = check_manifest(cfg)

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
        print(f"[FAIL] 自研契约违例 {len(bad)} 处（相对链接 {links_total} 条，断链/锚点问题 {len(link_bad)} 条）")
        return 1
    print(f"[PASS] 自研契约通过：{len(SELF_AUTHORED)} 项自研资产在位且未落入上游目录；"
          f"相对链接 {links_total} 条（README 仓库前缀按技能根映射），断链/锚点问题 0，"
          "无外部技能引用；manifest 治理校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
