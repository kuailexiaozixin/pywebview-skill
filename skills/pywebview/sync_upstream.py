#!/usr/bin/env python3
"""pywebview 技能上游同步脚本。

用法:
    python sync_upstream.py --check                 # 只读检测
    python sync_upstream.py --check --fail-on-stale # 检测到可更新/需修复时 exit 1
    python sync_upstream.py --only pywebview-core   # 仅处理指定 source
    python sync_upstream.py --force pywebview-core  # 强制重拉指定 source

机制（按 manifest 的 pin_type 分流）:
  A. commit 源：git ls-remote/API 取最新 commit -> 下载 GitHub 官方 tarball
     -> 流式解包与路径/规模校验 -> exclude -> scope（保留 license_files）
     -> 必需文件校验 -> 同卷暂存后原子替换 local_dir。
  B. tree 源（monorepo 子树，带 subpath）：解析 commit -> GitHub API 取子树清单
     -> 按 exclude 裁剪 -> 逐 blob 读取并校验 git blob SHA -> 原子替换 local_dir。
     pinned_sha 是子树 tree SHA；非平凡数量 blob 需 GH_TOKEN/GITHUB_TOKEN。

约束:
  - 只写 local_dir、manifest.json、SYNCLOG.md；不触碰任何自研文档/脚本。
  - 同步前检查工作区脏状态（--allow-dirty 显式放行）。
  - 官方下载域之外的镜像一律不走；不使用 release EXE 下载逻辑。
  - token 仅从环境变量（含 Windows 用户级 GH_TOKEN）读取，不落盘、不打印。
"""
from __future__ import annotations

import argparse
import base64
import binascii
import ctypes
import fnmatch
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path, PurePosixPath

SKILL_ROOT = Path(__file__).resolve().parent
MANIFEST = SKILL_ROOT / "manifest.json"
SYNCLOG = SKILL_ROOT / "SYNCLOG.md"
UA = "pywebview-sync/1.0"
API_TIMEOUT = 120
GIT_TIMEOUT = 30
DOWNLOAD_TIMEOUT = 600

# 解包资源护栏
EXTRACT_MAX_MEMBERS = 20_000
EXTRACT_MAX_FILE_SIZE = 128 * 1024 * 1024
EXTRACT_MAX_TOTAL_SIZE = 512 * 1024 * 1024
MAX_TARBALL_BYTES = 512 * 1024 * 1024
API_BLOB_PARALLEL = 6
API_UNAUTH_SAFE_BLOBS = 50  # 未认证 60 次/小时，预留 commit/tree 调用


def _default_sync_tmp() -> Path:
    if os.name == "nt":
        return Path("C:/tmp")
    return Path(tempfile.gettempdir()) / "pywebview-sync"


SYNC_TMP_BASE = Path(os.environ.get("PYWEBVIEW_SYNC_TMP") or _default_sync_tmp())


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """超时时连同子进程（git-remote-https）一起终止，避免管道句柄导致继续等待。"""
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return
        except Exception:
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            return
        except Exception:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def run(cmd: list[str], timeout: int = GIT_TIMEOUT) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    extra = {} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", env=env, **extra,
    )
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        try:
            proc.communicate(timeout=5)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def _github_token() -> str:
    return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""


def _inject_github_token() -> None:
    """仅当 GH_TOKEN/GITHUB_TOKEN 均未设置时，从 Windows 用户级环境变量读取 GH_TOKEN。"""
    if _github_token() or sys.platform != "win32":
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            val, _ = winreg.QueryValueEx(k, "GH_TOKEN")
        if val:
            os.environ["GH_TOKEN"] = val
    except Exception:
        pass


def _api_get(url: str):
    """GitHub REST API GET；401/403/404/429 立即失败不重试，不回显 token。"""
    token = _github_token()
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last = "unknown"
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=API_TIMEOUT) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            last = f"HTTP {exc.code}"
            if exc.code in (401, 403, 404, 429):
                hint = "；请设置 GH_TOKEN/GITHUB_TOKEN 提升配额" if exc.code in (403, 429) else ""
                print(f"    API 请求失败 ({last}){hint}: {url.split('?')[0]}")
                return None
        except Exception as exc:
            last = type(exc).__name__
    print(f"    API 请求失败 ({last}): {url.split('?')[0]}")
    return None


def _api_commit_sha(repo: str, ref: str) -> str | None:
    d = _api_get(f"https://api.github.com/repos/{repo}/commits/"
                 f"{urllib.parse.quote(ref, safe='')}")
    if isinstance(d, dict) and isinstance(d.get("sha"), str):
        return d["sha"]
    return None


def remote_commit(repo: str, ref: str) -> str | None:
    """有 token 时优先 GitHub API（配额充足），否则优先 git ls-remote；互为后备。"""
    api_first = bool(_github_token())
    if api_first:
        sha = _api_commit_sha(repo, ref)
        if sha:
            return sha
    patterns = [f"refs/heads/{ref}", f"refs/tags/{ref}", f"refs/tags/{ref}^{{}}"]
    try:
        r = run(["git", "ls-remote", f"https://github.com/{repo}.git", *patterns])
        if r.returncode == 0:
            refs: dict[str, str] = {}
            for line in r.stdout.splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1] in patterns:
                    refs[parts[1]] = parts[0]
            for key in (f"refs/heads/{ref}", f"refs/tags/{ref}^{{}}", f"refs/tags/{ref}"):
                if refs.get(key):
                    return refs[key]
    except (OSError, subprocess.SubprocessError):
        pass
    return None if api_first else _api_commit_sha(repo, ref)


def fetch_subtree(src: dict) -> dict | None:
    """取 ref 最新 commit 对应子树清单；返回 {commit, sha, entries} 或 None。"""
    repo, subpath = src["repo"], src.get("subpath", "")
    if not subpath:
        print(f"  [{src['id']}] pin_type=tree 但缺少 subpath")
        return None
    commit = remote_commit(repo, src["ref"])
    if not commit:
        print(f"  [{src['id']}] 无法获取远端 commit")
        return None
    url = (f"https://api.github.com/repos/{repo}/git/trees/"
           f"{commit}:{urllib.parse.quote(subpath, safe='/')}?recursive=1")
    tree = _api_get(url)
    if (not isinstance(tree, dict) or tree.get("truncated")
            or not isinstance(tree.get("sha"), str)
            or not isinstance(tree.get("tree"), list)):
        print(f"  [{src['id']}] 子树清单获取失败或被截断")
        return None
    return {"commit": commit, "sha": tree["sha"], "entries": tree["tree"]}


def remote_pin(src: dict) -> str | None:
    """返回 source 的远端 pin：commit 源取 commit SHA，tree 源取子树 tree SHA。"""
    pin_type = src.get("pin_type") or ("tree" if src.get("subpath") else "commit")
    if pin_type == "tree":
        fetched = fetch_subtree(src)
        return fetched["sha"] if fetched else None
    return remote_commit(src["repo"], src["ref"])


def _git_blob_sha(content: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()


def _new_stage(tag: str) -> Path:
    base = SYNC_TMP_BASE
    try:
        base.mkdir(parents=True, exist_ok=True)
    except OSError:
        base = Path(tempfile.gettempdir())
    stage = base / f"pvs-{tag[:8]}-{uuid.uuid4().hex[:8]}"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    return stage


def _safe_target(root: Path, rel: str) -> Path | None:
    """把 POSIX 相对路径安全映射到 root 内；越界/盘符/反斜杠返回 None。"""
    if not rel or rel.startswith("/") or "\\" in rel or ":" in rel:
        return None
    parts = PurePosixPath(rel).parts
    if not parts or ".." in parts:
        return None
    root_res = root.resolve()
    target = (root_res.joinpath(*parts)).resolve()
    try:
        target.relative_to(root_res)
    except ValueError:
        return None
    return target


def _snapshot_fingerprint(stage: Path) -> str:
    """按相对路径排序，对「posix 路径 + 完整字节」计算 SHA-256；唯一实现。"""
    h = hashlib.sha256()
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(stage).as_posix().encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def snapshot_is_current(src: dict, local_dir: Path | None = None) -> bool:
    """目录存在且全量指纹等于 manifest.snapshot_sha256 才算最新。"""
    snap = src.get("snapshot_sha256", "")
    directory = local_dir or (SKILL_ROOT / src["local_dir"])
    return bool(snap) and directory.is_dir() and _snapshot_fingerprint(directory) == snap


def _download_tarball(repo: str, sha: str) -> bytes | None:
    """只走 GitHub 官方域名下载 tarball，并限制归档体积。"""
    allowed_hosts = {"codeload.github.com", "github.com", "objects.githubusercontent.com"}
    channels = [
        f"https://codeload.github.com/{repo}/tar.gz/{sha}",
        f"https://github.com/{repo}/archive/{sha}.tar.gz",
    ]
    for url in channels:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
                host = (urllib.parse.urlparse(resp.geturl()).hostname or "").lower()
                if host not in allowed_hosts:
                    print(f"    拒绝非 GitHub 域名响应: {host}")
                    continue
                data = resp.read(MAX_TARBALL_BYTES + 1)
            if len(data) > MAX_TARBALL_BYTES:
                print(f"    归档超过上限 {MAX_TARBALL_BYTES // (1024 * 1024)} MB")
                continue
            if data:
                digest = hashlib.sha256(data).hexdigest()[:16]
                print(f"    下载成功: {url} ({len(data) // 1024} KB, archive sha256 {digest})")
                return data
        except Exception as exc:
            print(f"    下载失败 {url}: {type(exc).__name__}")
    return None


def _extract_tarball(repo: str, sha: str, data: bytes) -> Path | None:
    """流式解包 tar.gz 到同卷暂存目录，校验路径/规模/顶层目录名；失败清理。"""
    expected_top = f"{repo.rsplit('/', 1)[-1]}-{sha}"
    stage = _new_stage(sha)
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as gz:
            with tarfile.open(fileobj=gz, mode="r|") as tf:
                member_count = 0
                total_size = 0
                for member in tf:
                    member_count += 1
                    if member_count > EXTRACT_MAX_MEMBERS:
                        raise ValueError("成员数超限")
                    target = _safe_target(stage, member.name)
                    if target is None:
                        raise ValueError(f"不安全路径: {member.name}")
                    if member.isdir():
                        target.mkdir(parents=True, exist_ok=True)
                    elif member.isfile():
                        if member.size < 0 or member.size > EXTRACT_MAX_FILE_SIZE:
                            raise ValueError(f"单文件大小超限: {member.name}")
                        total_size += member.size
                        if total_size > EXTRACT_MAX_TOTAL_SIZE:
                            raise ValueError("解包总大小超限")
                        target.parent.mkdir(parents=True, exist_ok=True)
                        src = tf.extractfile(member)
                        if src is None:
                            raise ValueError(f"无法读取成员: {member.name}")
                        with open(target, "wb") as out:
                            shutil.copyfileobj(src, out)
                # 符号链接/硬链接/设备默认跳过，不移入磁盘
    except Exception as exc:
        print(f"    解包失败: {type(exc).__name__}: {exc}")
        shutil.rmtree(stage, ignore_errors=True)
        return None

    top_dirs = [d for d in stage.iterdir() if d.is_dir()]
    if len(top_dirs) != 1 or top_dirs[0].name != expected_top:
        actual = ", ".join(d.name for d in top_dirs[:3]) or "<无>"
        print(f"    归档顶层目录不符: 期望 {expected_top}, 实际 {actual}")
        shutil.rmtree(stage, ignore_errors=True)
        return None
    payload = stage.parent / f"{stage.name}-root"
    try:
        if payload.exists():
            shutil.rmtree(payload)
        os.replace(top_dirs[0], payload)
    except OSError as exc:
        print(f"    暂存目录整理失败: {type(exc).__name__}")
        shutil.rmtree(stage, ignore_errors=True)
        return None
    shutil.rmtree(stage, ignore_errors=True)
    return payload


def apply_exclude(stage: Path, patterns: dict) -> tuple[int, int]:
    """按 exclude 模式删除无用文件。返回 (删除项数, 释放字节数)。"""
    all_patterns = list(patterns.get("mandatory", [])) + list(patterns.get("media", []))
    if not all_patterns:
        return 0, 0
    removed = 0
    freed = 0
    dir_pats = [p for p in all_patterns if p.endswith("/")]
    file_pats = [p for p in all_patterns if not p.endswith("/")]
    for pat in dir_pats:
        d = stage / pat.rstrip("/")
        if d.exists() and d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            removed += 1
    for p in list(stage.rglob("*")):
        if p == stage or not p.exists():
            continue
        rel = p.relative_to(stage).as_posix()
        if not any(fnmatch.fnmatch(rel, pat) for pat in file_pats):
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


# ── 社区案例 scope：仅保留 pywebview 相关代码 + 许可证文件 ─────────────────────
SCOPE_TEXT_EXTS = frozenset({
    ".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".json", ".toml",
    ".txt", ".spec", ".iss", ".bat", ".ps1", ".sh", ".yml", ".yaml", ".c",
    ".h", ".cs", ".swift", ".cfg", ".ini", ".gradle", ".xml", ".md", ".in",
    ".rs", ".java", ".kt",
})
SCOPE_CONTENT_RE = re.compile(
    rb"webview|pywebview|js_api|create_window|evaluate_js|js_bridge"
    rb"|window\.pywebview|chrome\.webview",
    re.IGNORECASE,
)
SCOPE_MAX_SCAN_BYTES = 2 * 1024 * 1024


def _prune_empty_dirs(stage: Path) -> None:
    for d in sorted((p for p in stage.rglob("*") if p.is_dir()),
                    key=lambda p: len(p.parts), reverse=True):
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass


def apply_scope(stage: Path, scope: dict, preserve: tuple[str, ...] = ()) -> tuple[int, int]:
    """按 scope 裁剪 stage；preserve（license_files）始终保留。"""
    if not scope:
        return 0, 0
    keep_exact = {p.replace("\\", "/") for p in scope.get("keep", [])}
    keep_exact.update(p.replace("\\", "/") for p in preserve)
    keep_globs = list(scope.get("keep_globs", []))
    removed = 0
    freed = 0
    for p in sorted(stage.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(stage).as_posix()
        if rel in keep_exact or any(fnmatch.fnmatch(rel, g) for g in keep_globs):
            continue
        if p.suffix.lower() in SCOPE_TEXT_EXTS:
            try:
                if (p.stat().st_size <= SCOPE_MAX_SCAN_BYTES
                        and SCOPE_CONTENT_RE.search(p.read_bytes())):
                    continue
            except OSError:
                pass
        try:
            freed += p.stat().st_size
            p.unlink()
            removed += 1
        except OSError:
            print(f"    [跳过] 无权限: {rel}")
    _prune_empty_dirs(stage)
    return removed, freed


def _assert_unlocked(path: Path) -> None:
    if not path.exists():
        return
    files = [path] if path.is_file() else [f for f in path.rglob("*") if f.is_file()]
    locked = []
    for f in files:
        try:
            with open(f, "r+b"):
                pass
        except OSError:
            locked.append(str(f))
    if locked:
        raise RuntimeError(f"存在被占用文件，中止清理（前 5 项）：{locked[:5]}")


def _recycle_to_bin(path: Path) -> None:
    """移入 Windows 回收站；失败抛异常，由调用方降级为保留备份。"""
    if os.name != "nt":
        raise RuntimeError("回收站仅支持 Windows")
    _assert_unlocked(path)
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.UINT), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    flags = 0x0004 | 0x0010 | 0x0040 | 0x0400  # SILENT|NOCONFIRMATION|ALLOWUNDO|NOERRORUI
    op = SHFILEOPSTRUCTW(None, 3, str(path.resolve()) + "\0\0", None,
                         flags, False, None, None)
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or bool(op.fAnyOperationsAborted) or path.exists():
        raise RuntimeError(f"rc={rc}")


def _retire_backup(path: Path) -> None:
    """清理备份永不抛异常：Windows 进回收站且失败保留；其他平台原地保留。"""
    if os.name != "nt":
        print(f"    [提示] 非 Windows 平台保留备份：{path}（确认无误后可手工删除）")
        return
    try:
        _recycle_to_bin(path)
    except Exception as exc:
        print(f"    [警告] 备份未能移入回收站（{exc}），已原地保留：{path}")


def _move_stage(stage: Path, target: Path) -> None:
    """把 stage 放到 target：同卷 os.replace；跨卷先复制到同卷隐藏目录再原子改名。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(stage, target)
        return
    except OSError:
        pass
    sibling = target.parent / f".{target.name}.new-{uuid.uuid4().hex[:8]}"
    try:
        shutil.copytree(stage, sibling)
        os.replace(sibling, target)
    except Exception:
        shutil.rmtree(sibling, ignore_errors=True)
        raise
    shutil.rmtree(stage, ignore_errors=True)


def atomic_replace(stage: Path, target: Path) -> None:
    """目录交换：旧目录改名备份 -> 新目录就位 -> 失败回滚；备份清理失败只告警。"""
    target = target.resolve()
    backup: Path | None = None
    if target.exists():
        backup = target.parent / f".{target.name}.old-{uuid.uuid4().hex[:8]}"
        os.replace(target, backup)
    try:
        _move_stage(stage, target)
    except Exception:
        if backup is not None and backup.exists() and not target.exists():
            os.replace(backup, target)
        raise
    if backup is not None:
        try:
            _retire_backup(backup)
        except Exception as exc:
            print(f"    [警告] 备份清理异常，已保留 {backup}: {exc}")


def load_manifest() -> dict:
    data = json.loads(MANIFEST.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError(f"manifest 结构非法: {MANIFEST}")
    return data


def _subtree_kept(blobs: list[dict], exclude: dict, preserve: tuple[str, ...] = ()) -> list[dict]:
    pats = list(exclude.get("mandatory", [])) + list(exclude.get("media", []))
    if not pats:
        return blobs
    keep_files = {p.replace("\\", "/") for p in preserve}
    dirs = [p.rstrip("/") for p in pats if p.endswith("/")]
    files = [p for p in pats if not p.endswith("/")]
    kept = []
    for b in blobs:
        rel = b["path"]
        if rel in keep_files:
            kept.append(b)
            continue
        if any(rel == d or rel.startswith(d + "/") for d in dirs):
            continue
        if any(fnmatch.fnmatch(rel, p) for p in files):
            continue
        kept.append(b)
    return kept


def _fetch_blob(repo: str, entry: dict) -> tuple[str, bytes]:
    blob = _api_get(f"https://api.github.com/repos/{repo}/git/blobs/{entry['sha']}")
    if not isinstance(blob, dict) or blob.get("encoding") != "base64":
        raise RuntimeError(f"blob 下载失败: {entry['path']}")
    try:
        content = base64.b64decode("".join(str(blob.get("content", "")).split()))
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError(f"blob base64 非法: {entry['path']} ({type(exc).__name__})") from exc
    if _git_blob_sha(content) != entry["sha"]:
        raise RuntimeError(f"blob 校验不符: {entry['path']}")
    return entry["path"], content


def _fetch_blobs(repo: str, blobs: list[dict]) -> dict[str, bytes]:
    payloads: dict[str, bytes] = {}
    if not blobs:
        return payloads
    with ThreadPoolExecutor(max_workers=min(API_BLOB_PARALLEL, len(blobs))) as pool:
        futures = {pool.submit(_fetch_blob, repo, b): b for b in blobs}
        try:
            for fut in as_completed(futures):
                rel, content = fut.result()
                payloads[rel] = content
        except Exception:
            for fut in futures:
                fut.cancel()
            raise
    return payloads


def sync_subtree(src: dict, cfg: dict, *, force: bool = False,
                 check_only: bool = False) -> str:
    """同步 monorepo 子树源；返回 up-to-date | synced | stale | failed。"""
    sid = src["id"]
    repo, pinned = src["repo"], src.get("pinned_sha", "")
    local_dir = SKILL_ROOT / src["local_dir"]
    fetched = fetch_subtree(src)
    if fetched is None:
        return "failed"
    head, entries = fetched["sha"], fetched["entries"]
    blobs = [x for x in entries if isinstance(x, dict) and x.get("type") == "blob"
             and isinstance(x.get("path"), str) and isinstance(x.get("sha"), str)]
    size_total = sum(int(x.get("size", 0) or 0) for x in blobs)
    print(f"  [{sid}] 子树识别 {len(blobs)} 文件 / {size_total // 1024} KB, tree {head[:12]}")

    current = head == pinned and snapshot_is_current(src, local_dir)
    if current and (not force or check_only):
        print(f"  [{sid}] 已是最新 (tree {head[:12]})")
        return "up-to-date"
    if check_only:
        if head == pinned:
            print(f"  [{sid}] 需修复（本地快照缺失或指纹不符, tree {head[:12]}）")
        else:
            print(f"  [{sid}] 需更新 (tree {pinned[:12]} -> {head[:12]})")
        return "stale"
    if head == pinned:
        print(f"  [{sid}] 本地快照缺失或指纹不符，重拉 tree {head[:12]}")
    else:
        print(f"  [{sid}] {pinned[:12]} -> {head[:12]}")

    exclude = cfg.get("exclude", {}).get(sid, {})
    kept = _subtree_kept(blobs, exclude, tuple(src.get("license_files", [])))
    print(f"  [{sid}] 裁剪 {len(blobs) - len(kept)} 项, 保留 {len(kept)} 项")
    if not kept:
        print(f"  [{sid}] 裁剪后为空，中止")
        return "failed"
    if len(kept) > API_UNAUTH_SAFE_BLOBS and not _github_token():
        print(f"  [{sid}] 需 {len(kept)} 次 blob API 调用，未认证配额（60 次/小时）不足；"
              "请先设置 GH_TOKEN/GITHUB_TOKEN")
        return "failed"

    try:
        payloads = _fetch_blobs(repo, kept)
        stage = _new_stage(sid)
        try:
            for rel, content in payloads.items():
                target = _safe_target(stage, rel)
                if target is None:
                    raise RuntimeError(f"子树路径不安全: {rel}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            for rel in src.get("license_files", []):
                if _safe_target(stage, rel) is None or not (stage / rel).is_file():
                    raise RuntimeError(f"缺少许可证文件: {rel}")
            fingerprint = _snapshot_fingerprint(stage)
            atomic_replace(stage, local_dir)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
    except Exception as exc:
        print(f"  [{sid}] 同步失败: {exc}")
        return "failed"

    commit_manifest(src, {
        "pinned_sha": head,
        "last_synced": str(date.today()),
        "snapshot_sha256": fingerprint,
    })
    append_synclog(
        f"| {date.today()} | {sid} | subtree/tree-api | {head[:12]} | {len(payloads)} 文件 |"
    )
    print(f"  [{sid}] 完成 ({len(payloads)} 文件, 逐 blob 校验通过)")
    return "synced"


def commit_manifest(src: dict, updates: dict) -> None:
    """原子更新 manifest.json 中指定 source 的字段。"""
    data = load_manifest()
    for s in data["sources"]:
        if s.get("id") == src.get("id"):
            s.update(updates)
            break
    payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8-sig")
    fd, tmp = tempfile.mkstemp(dir=str(MANIFEST.parent), prefix=".manifest.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, MANIFEST)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def append_synclog(line: str) -> None:
    with open(SYNCLOG, "a", encoding="utf-8", newline="\n") as f:
        if f.tell() == 0:
            f.write("# pywebview 技能上游同步日志\n\n")
            f.write("| 日期 | 来源 | 方式 | 新 commit | 规模 |\n")
            f.write("|---|---|---|---|---|\n")
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())


def _required_files(src: dict) -> list[str]:
    required = list(src.get("license_files", []))
    if src.get("id") == "pywebview-core":
        required += [
            "webview/__init__.py",
            "webview/js/api.js",
            "webview/window.py",
            "webview/platforms/edgechromium.py",
        ]
    return list(dict.fromkeys(required))


def sync_one(src: dict, cfg: dict, *, force: bool = False,
             check_only: bool = False) -> str:
    """同步常规 commit 源；返回 up-to-date | synced | stale | failed。"""
    sid = src["id"]
    repo, ref = src["repo"], src["ref"]
    local_dir = SKILL_ROOT / src["local_dir"]
    pinned = src.get("pinned_sha", "")

    head = remote_commit(repo, ref)
    if head is None:
        print(f"  [{sid}] 无法获取最新 commit，跳过")
        return "failed"

    current = head == pinned and snapshot_is_current(src, local_dir)
    if current and (not force or check_only):
        print(f"  [{sid}] 已是最新 ({head[:12]})")
        return "up-to-date"
    if check_only:
        if head == pinned:
            print(f"  [{sid}] 需修复（本地快照缺失或指纹不符, commit {head[:12]}）")
        else:
            print(f"  [{sid}] 需更新 ({pinned[:12]} -> {head[:12]})")
        return "stale"
    if head == pinned:
        print(f"  [{sid}] 本地快照缺失或指纹不符，重拉 commit {head[:12]}")
    else:
        print(f"  [{sid}] {pinned[:12]} -> {head[:12]}")

    data = _download_tarball(repo, head)
    if data is None:
        print(f"  [{sid}] 所有官方下载通道失败")
        return "failed"
    stage = _extract_tarball(repo, head, data)
    if stage is None:
        print(f"  [{sid}] 解包失败")
        return "failed"

    try:
        exclude_cfg = cfg.get("exclude", {}).get(sid, {})
        if exclude_cfg:
            removed, freed = apply_exclude(stage, exclude_cfg)
            if removed:
                print(f"  [{sid}] 剔除 {removed} 项 ({freed // 1024} KB)")
        scope_cfg = cfg.get("scope", {}).get(sid, {})
        preserve = tuple(src.get("license_files", []))
        if scope_cfg:
            removed, freed = apply_scope(stage, scope_cfg, preserve)
            left = sum(1 for p in stage.rglob("*") if p.is_file())
            print(f"  [{sid}] scope 裁剪 {removed} 项 ({freed // 1024} KB)，保留 {left} 个文件")
        if not any(p.is_file() for p in stage.rglob("*")):
            raise RuntimeError("同步结果为空，拒绝替换")
        missing = [rel for rel in _required_files(src) if not (stage / rel).is_file()]
        if missing:
            raise RuntimeError("缺少必需文件: " + ", ".join(missing))
        fingerprint = _snapshot_fingerprint(stage)
        print(f"  [{sid}] replacing {local_dir.name}/ ...")
        atomic_replace(stage, local_dir)
    except Exception as exc:
        print(f"  [{sid}] 处理失败: {exc}")
        shutil.rmtree(stage, ignore_errors=True)
        return "failed"

    commit_manifest(src, {
        "pinned_sha": head,
        "last_synced": str(date.today()),
        "snapshot_sha256": fingerprint,
    })
    file_count = sum(1 for p in local_dir.rglob("*") if p.is_file())
    append_synclog(
        f"| {date.today()} | {sid} | tarball | {head[:12]} | {file_count} 文件 |"
    )
    print(f"  [{sid}] 完成 ({file_count} 文件)")
    return "synced"


def _assert_clean_workspace() -> None:
    if not (SKILL_ROOT / ".git").exists():
        return
    try:
        p = subprocess.run(
            ["git", "status", "--porcelain"], cwd=str(SKILL_ROOT),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
    except OSError as exc:
        raise RuntimeError(f"无法执行 git status: {exc}") from exc
    if p.returncode != 0:
        raise RuntimeError(f"git 工作区状态不可判定（rc={p.returncode}）")
    dirty = [line for line in p.stdout.splitlines() if line.strip()]
    if dirty:
        raise RuntimeError(
            f"技能目录有 {len(dirty)} 项未提交变更；请先提交/还原，或显式追加 --allow-dirty"
        )


def main(argv: list[str] | None = None) -> int:
    _inject_github_token()
    parser = argparse.ArgumentParser(description="pywebview 技能上游同步")
    parser.add_argument("--check", action="store_true", help="仅检测，不写盘")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--only", nargs="+", metavar="ID", help="仅处理指定 source（不强制重拉）")
    group.add_argument("--force", nargs="+", metavar="ID",
                       help="强制重拉指定 source；与 --check 同用时仅作筛选")
    parser.add_argument("--fail-on-stale", action="store_true",
                        help="与 --check 同用：存在 stale（可更新/需修复）时 exit 1")
    parser.add_argument("--allow-dirty", action="store_true",
                        help="允许在技能目录存在未提交变更时继续写入同步")
    args = parser.parse_args(argv)

    try:
        cfg = load_manifest()
    except (OSError, ValueError) as exc:
        print(f"[错误] manifest 不可用: {exc}", file=sys.stderr)
        return 2
    requested = args.only or args.force or []
    known = {s.get("id") for s in cfg["sources"]}
    unknown = [sid for sid in requested if sid not in known]
    if unknown:
        print(f"[错误] 未知 source: {', '.join(unknown)}", file=sys.stderr)
        return 2
    if not args.check and not args.allow_dirty:
        try:
            _assert_clean_workspace()
        except Exception as exc:
            print(f"[中止] {exc}")
            return 1
    selected = set(requested) if requested else None
    force_write = bool(args.force) and not args.check
    if args.check and args.force:
        print("[提示] --check 为只读模式：--force 仅作筛选，不强制判定为 stale")

    print(f"pywebview 上游同步 ({'检测模式' if args.check else '同步模式'})")
    print("=" * 50)
    results: list[tuple[str, str]] = []
    for src in cfg["sources"]:
        sid = src.get("id", "")
        if selected and sid not in selected:
            continue
        pin_type = src.get("pin_type") or ("tree" if src.get("subpath") else "commit")
        if pin_type == "tree":
            status = sync_subtree(src, cfg, force=force_write, check_only=args.check)
        else:
            status = sync_one(src, cfg, force=force_write, check_only=args.check)
        results.append((sid, status))

    print("=" * 50)
    icons = {"synced": "V", "up-to-date": "=", "stale": "^", "failed": "X"}
    for sid, st in results:
        print(f"  {icons.get(st, '?')} {sid}: {st}")
    failed = any(st == "failed" for _, st in results)
    stale = any(st == "stale" for _, st in results)
    if failed or (args.check and args.fail_on_stale and stale):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
