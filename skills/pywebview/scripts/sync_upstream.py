#!/usr/bin/env python3
"""pywebview 技能上游同步脚本。

用法:
    python scripts/sync_upstream.py --check      # 仅检测更新，不替换
    python scripts/sync_upstream.py              # 检测并同步有更新的上游
    python scripts/sync_upstream.py --force <id> # 强制重拉指定 source

机制:
  1. 读 manifest.json 中每路上游的 repo/ref/local_dir/pinned_sha
  2. 经 git ls-remote 查询 ref 最新 commit，无变化则跳过
  3. 下载 codeload tarball → 解包到 stage → 按 exclude 剔除 → 校验 → 原子替换 local_dir
  4. 更新 manifest.json（pinned_sha / last_synced），追加 SYNCLOG.md

约束:
  - 本脚本只写 local_dir、manifest.json、SYNCLOG.md，绝不触碰 SKILL.md / references/ 等自研文件。
  - exclude 在同步前（解包后、替换前）执行，确保落盘产物已剔除无用文件。
  - 不影响 pywebview 运行功能代码（webview/*.py、webview/js/*、webview/lib/*、interop/android/ 等）绝不出现在 exclude 中。
"""
from __future__ import annotations

import fnmatch
import gzip
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = SKILL_ROOT / "manifest.json"
SYNCLOG = SKILL_ROOT / "SYNCLOG.md"
TIMEOUT = 120
DOWNLOAD_TIMEOUT = 600

# 解包资源护栏
EXTRACT_MAX_MEMBERS = 20_000
EXTRACT_MAX_FILE_SIZE = 128 * 1024 * 1024
EXTRACT_MAX_TOTAL_SIZE = 512 * 1024 * 1024

# 解包根必须短：Windows MAX_PATH=260，pywebview 最深成员路径 ~100 字符，
# 基目录取 C:/tmp 可留足余量。可用 PYWEBVIEW_SYNC_TMP 覆盖。
SYNC_TMP_BASE = Path(os.environ.get("PYWEBVIEW_SYNC_TMP", "C:/tmp"))


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          timeout=kw.pop("timeout", TIMEOUT), **kw)


def load_manifest() -> dict:
    data = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(f"manifest 结构非法: {MANIFEST}")
    return data


def latest_sha(repo: str, ref: str) -> str | None:
    """经 git ls-remote 查询 ref 最新 commit。"""
    patterns = [f"refs/heads/{ref}", f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}"]
    for _ in range(3):
        try:
            r = run(["git", "ls-remote", f"https://github.com/{repo}.git", *patterns])
            if r.returncode == 0:
                refs: dict[str, str] = {}
                for line in r.stdout.splitlines():
                    parts = line.split()
                    if len(parts) != 2 or parts[1] not in patterns:
                        continue
                    refs[parts[1]] = parts[0]
                # 优先 head，其次 peeled tag
                if f"refs/heads/{ref}" in refs:
                    return refs[f"refs/heads/{ref}"]
                peeled = refs.get(f"refs/tags/{ref}^{{}}")
                if peeled:
                    return peeled
                if f"refs/tags/{ref}" in refs:
                    return refs[f"refs/tags/{ref}"]
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def _download_tarball(repo: str, sha: str) -> bytes | None:
    """下载 tarball，通道：codeload 直连 → github archive 直连 → gh-proxy 镜像。"""
    import urllib.request

    channels = [
        f"https://codeload.github.com/{repo}/tar.gz/{sha}",
        f"https://github.com/{repo}/archive/{sha}.tar.gz",
        f"https://gh-proxy.com/https://github.com/{repo}/archive/{sha}.tar.gz",
    ]
    for url in channels:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pywebview-sync/1.0"})
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                data = resp.read()
                if len(data) > 0:
                    print(f"    下载成功: {url} ({len(data)//1024} KB)")
                    return data
        except Exception as e:
            print(f"    下载失败 {url}: {type(e).__name__}")
    return None


def _extract_tarball(repo: str, sha: str, data: bytes) -> Path | None:
    """安全解包 tar.gz 到临时目录；返回仓库顶层目录路径或 None。"""
    try:
        raw = gzip.GzipFile(fileobj=io.BytesIO(data)).read()
    except (OSError, EOFError) as e:
        print(f"    gzip 不完整: {type(e).__name__}")
        return None

    base = SYNC_TMP_BASE
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        base = Path(tempfile.gettempdir())

    stage = base / f"pvs-{sha[:8]}-{uuid.uuid4().hex[:6]}"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)

    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
            member_count = 0
            total_size = 0
            for member in tf.getmembers():
                member_count += 1
                if member_count > EXTRACT_MAX_MEMBERS:
                    print(f"    成员数超限，中止")
                    return None
                if member.name.startswith("/") or ".." in member.name.split("/"):
                    print(f"    不安全路径: {member.name}")
                    return None
                if member.isfile():
                    total_size += member.size
                    if member.size > EXTRACT_MAX_FILE_SIZE:
                        print(f"    单文件超限: {member.name}")
                        return None
                    if total_size > EXTRACT_MAX_TOTAL_SIZE:
                        print(f"    总大小超限")
                        return None
                target = stage / member.name
                target.parent.mkdir(parents=True, exist_ok=True)
                if member.isfile():
                    extract_file = tf.extractfile(member)
                    if extract_file is not None:
                        with open(target, "wb") as f:
                            shutil.copyfileobj(extract_file, f)
                elif member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"    解包异常: {e}")
        shutil.rmtree(stage, ignore_errors=True)
        return None

    # tarball 顶层是 <repo>-<sha>/ 格式，取第一层
    top_dirs = [d for d in stage.iterdir() if d.is_dir()]
    if len(top_dirs) == 1:
        repo_root = top_dirs[0]
        # 把实际根移到 stage 下（避免多一层无意义的包裹目录）
        for child in list(repo_root.iterdir()):
            target = stage / child.name
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(child), str(target))
        shutil.rmtree(repo_root, ignore_errors=True)
    return stage


def apply_exclude(stage: Path, patterns: dict) -> tuple[int, int]:
    """按 exclude 模式删除无用文件。返回 (删除项数, 释放字节数)。

    patterns: {"mandatory": [...], "media": [...]}
    匹配规则：以 / 结尾的模式匹配目录前缀（优先 rmtree）；其余用 fnmatch。
    目录级先处理（rmtree 更高效且避免深层文件锁定），文件级后处理。
    """
    all_patterns = list(patterns.get("mandatory", [])) + list(patterns.get("media", []))
    if not all_patterns:
        return 0, 0

    removed = 0
    freed = 0

    # 第一遍：目录前缀模式（以 / 结尾），直接 rmtree
    dir_pats = [p for p in all_patterns if p.endswith("/")]
    file_pats = [p for p in all_patterns if not p.endswith("/")]
    for pat in dir_pats:
        d = stage / pat.rstrip("/")
        if d.exists() and d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            removed += 1

    # 第二遍：文件/通配模式
    for p in list(stage.rglob("*")):
        if p == stage:
            continue
        if not p.exists():
            continue
        rel = p.relative_to(stage).as_posix()
        matched = any(fnmatch.fnmatch(rel, pat) for pat in file_pats)
        if not matched:
            continue
        if p.is_file():
            try:
                freed += p.stat().st_size
            except OSError:
                pass
            try:
                p.unlink()
            except PermissionError:
                print(f"    [跳过] 无权限: {rel}")
                continue
        elif p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        removed += 1
    return removed, freed


def _snapshot_fingerprint(stage: Path) -> str:
    """对 stage 下所有文件计算 SHA-256 指纹。"""
    h = hashlib.sha256()
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            rel = p.relative_to(stage).as_posix()
            h.update(rel.encode())
            h.update(p.read_bytes()[:1024])
    return h.hexdigest()


def atomic_replace(stage: Path, target: Path) -> None:
    """原子替换：备份旧 target → 移动 stage 到 target → 失败回滚。"""
    target = target.resolve()
    if target.exists():
        backup = target.parent / f".{target.name}.old-{uuid.uuid4().hex[:8]}"
        shutil.move(str(target), str(backup))
        try:
            shutil.copytree(stage, target)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            shutil.move(str(backup), str(target))
            raise
        shutil.rmtree(backup, ignore_errors=True)
    else:
        shutil.copytree(stage, target)


def commit_manifest(src: dict, updates: dict) -> None:
    """原子更新 manifest.json 中指定 source 的字段。"""
    data = load_manifest()
    for s in data["sources"]:
        if s.get("id") == src.get("id"):
            s.update(updates)
            break
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8-sig")
    fd, tmp = tempfile.mkstemp(dir=str(MANIFEST.parent), prefix=".manifest.", suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, MANIFEST)


def append_synclog(line: str) -> None:
    with open(SYNCLOG, "a", encoding="utf-8", newline="\n") as f:
        if f.tell() == 0:
            f.write("# pywebview 技能上游同步日志\n\n")
            f.write("| 日期 | 来源 | 方式 | 新 commit | 规模 |\n")
            f.write("|---|---|---|---|---|\n")
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def sync_one(src: dict, cfg: dict, *, force: bool = False, check_only: bool = False) -> str:
    """同步单路上游。返回状态：'up-to-date' | 'synced' | 'failed'。"""
    repo = src["repo"]
    ref = src["ref"]
    local_dir = SKILL_ROOT / src["local_dir"]
    pinned = src.get("pinned_sha", "")

    head = latest_sha(repo, ref)
    if head is None:
        print(f"  [{src['id']}] 无法获取最新 SHA，跳过")
        return "failed"

    if not force and head == pinned:
        print(f"  [{src['id']}] 已是最新 ({head[:12]})")
        return "up-to-date"

    print(f"  [{src['id']}] {pinned[:12]} -> {head[:12]}")
    if check_only:
        return "up-to-date"

    # 下载 + 解包
    print(f"  [{src['id']}] downloading {repo}@{head[:8]} ...")
    data = _download_tarball(repo, head)
    if data is None:
        print(f"  [{src['id']}] 所有下载通道失败")
        return "failed"

    stage = _extract_tarball(repo, head, data)
    if stage is None:
        print(f"  [{src['id']}] 解包失败")
        return "failed"

    # 同步前剔除：apply exclude
    exclude_cfg = cfg.get("exclude", {}).get(src["id"], {})
    if exclude_cfg:
        removed, freed = apply_exclude(stage, exclude_cfg)
        if removed:
            print(f"  [{src['id']}] 剔除 {removed} 项 ({freed // 1024} KB)")

    # 校验：功能代码完整性（webview 核心目录存在）
    if src["id"] == "pywebview-core":
        core_files = [stage / "webview" / "__init__.py", stage / "webview" / "js" / "api.js"]
        for cf in core_files:
            if not cf.is_file():
                print(f"  [{src['id']}] 核心文件缺失 {cf}，中止")
                shutil.rmtree(stage, ignore_errors=True)
                return "failed"
        if (stage / "webview" / "lib").is_dir():
            print(f"  [{src['id']}] 功能代码校验通过（webview/lib/ 存在）")

    # 计算指纹
    fingerprint = _snapshot_fingerprint(stage)

    # 原子替换
    print(f"  [{src['id']}] replacing {local_dir.name}/ ...")
    try:
        atomic_replace(stage, local_dir)
    except Exception as e:
        print(f"  [{src['id']}] 替换失败: {e}")
        shutil.rmtree(stage, ignore_errors=True)
        return "failed"

    shutil.rmtree(stage, ignore_errors=True)

    # 更新 manifest
    updates = {
        "pinned_sha": head,
        "last_synced": str(date.today()),
        "snapshot_sha256": fingerprint,
    }
    commit_manifest(src, updates)

    # 日志
    file_count = sum(1 for _ in local_dir.rglob("*") if _.is_file())
    log_line = f"| {date.today()} | {src['id']} | tarball | {head[:12]} | {file_count} 文件 |"
    append_synclog(log_line)
    print(f"  [{src['id']}] 完成 ({file_count} 文件)")
    return "synced"


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="pywebview 技能上游同步")
    parser.add_argument("--check", action="store_true", help="仅检测，不替换")
    parser.add_argument("--force", nargs="+", metavar="ID", help="强制重拉指定 source")
    args = parser.parse_args()

    cfg = load_manifest()
    force_ids = set(args.force) if args.force else None

    print(f"pywebview 上游同步 ({'检测模式' if args.check else '同步模式'})")
    print("=" * 50)

    results = []
    for src in cfg["sources"]:
        src_id = src.get("id", "")
        if force_ids and src_id not in force_ids:
            continue
        status = sync_one(src, cfg, force=bool(force_ids), check_only=args.check)
        results.append((src_id, status))

    print("=" * 50)
    for sid, st in results:
        icon = {"synced": "V", "up-to-date": "=", "failed": "X"}.get(st, "?")
        print(f"  {icon} {sid}: {st}")

    if any(st == "failed" for _, st in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
