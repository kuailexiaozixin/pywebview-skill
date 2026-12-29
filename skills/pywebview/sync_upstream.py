#!/usr/bin/env python3
"""pywebview 技能上游同步脚本。

用法:
    python sync_upstream.py --check      # 仅检测更新，不替换
    python sync_upstream.py              # 检测并同步有更新的上游
    python sync_upstream.py --force <id> # 强制重拉指定 source

机制（两条通道，按 source 是否带 subpath 分流）:
  A. 常规源（无 subpath，现有 8 路）：
     1. git ls-remote 查询 ref 最新 commit，无变化则跳过
     2. 下载 codeload tarball → 解包到 stage → 按 exclude 剔除
        → 带 scope 的社区案例再按「pywebview 相关代码」白名单裁剪（apply_scope）
        → 校验 → 原子替换 local_dir
  B. monorepo 子树源（带 subpath，如 median-browser）：三段式，不整包下载
     1. 识别：git/trees API 只取子树清单 + blob SHA/size（纯元数据、零文件内容）
     2. 裁剪：内存按 exclude 白名单算保留集、先打印裁剪量（不联网、不写盘）
     3. 同步：逐 blob 取内容 + git blob SHA 逐字校验，全部通过才原地写 local_dir
     pinned_sha 用子树 tree SHA，故同一 monorepo 其它子目录变更不会误报漂移。
     4. 发布 EXE（带 release 块时）：从 README 的 Releases 链接锚定 repo → 读子树
        version.txt（version/url/sha256/size）→ releases API 按 tag 前缀确认最新 →
        下载 + SHA256/size/PE 三重校验 → 落盘；子树清理时保护 EXE 不被误删。
  两条通道最后都更新 manifest.json（pinned_sha / last_synced / snapshot_sha256）并追加 SYNCLOG.md。

约束:
  - 本脚本只写 local_dir、manifest.json、SYNCLOG.md，绝不触碰 SKILL.md / 开源社区案例解读/ / 官方案例解读/ / 源码解读/ 等自研文件。
  - exclude 在同步前执行，确保落盘产物已剔除无用文件。
  - 社区案例带 scope（manifest.scope.<id>）时只保留 pywebview 相关代码：
    文本源码内容命中 SCOPE_CONTENT_RE，或路径命中 scope.keep / scope.keep_globs，
    其余（媒体/模型/预编译产物/无关文档/前端构建物）不拉取。
  - 不影响 pywebview 运行功能代码（webview/*.py、webview/js/*、webview/lib/*、interop/android/ 等）绝不出现在 exclude 或 scope 中。
  - token 从进程环境或 Windows 用户级环境变量后备读取，不落盘、不打印、不覆盖已有、不硬编码路径。
"""
from __future__ import annotations

import base64
import ctypes
import fnmatch
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import uuid
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent
MANIFEST = SKILL_ROOT / "manifest.json"
SYNCLOG = SKILL_ROOT / "SYNCLOG.md"
TIMEOUT = 120
DOWNLOAD_TIMEOUT = 600

# 解包资源护栏
EXTRACT_MAX_MEMBERS = 20_000
EXTRACT_MAX_FILE_SIZE = 128 * 1024 * 1024
EXTRACT_MAX_TOTAL_SIZE = 512 * 1024 * 1024

# 解包根必须短：Windows MAX_PATH=260，pywebview 最深成员路径 ~100 字符，
# 基目录取 C:/tmp 可留足余量；非 Windows 用系统临时目录。可用 PYWEBVIEW_SYNC_TMP 覆盖。
def _default_sync_tmp() -> Path:
    if os.name == "nt":
        return Path("C:/tmp")
    return Path(tempfile.gettempdir()) / "pywebview-sync"


SYNC_TMP_BASE = Path(os.environ.get("PYWEBVIEW_SYNC_TMP") or _default_sync_tmp())


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          timeout=kw.pop("timeout", TIMEOUT), **kw)


def _inject_github_token() -> None:
    """把本机已登录的 GitHub token 后备注入 os.environ（不落盘、不打印、不覆盖已有）。

    仅当 GH_TOKEN/GITHUB_TOKEN 均未设置时，从 Windows 用户级环境变量读取。
    非 Windows 或读取失败静默跳过，不硬编码任何凭据或用户路径。
    """
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return
    if sys.platform != "win32":
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            val, _ = winreg.QueryValueEx(k, "GH_TOKEN")
        if val:
            os.environ["GH_TOKEN"] = val
    except Exception:
        pass


def _api_get(url: str) -> dict | None:
    """GitHub REST API GET，带 token、带重试、不回显 token 或命令。"""
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    headers = {
        "User-Agent": "pywebview-sync/1.0",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for _ in range(3):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read())
        except Exception as e:
            last = type(e).__name__
    print(f"    API 请求失败 ({last}): {url.split('?')[0]}")
    return None


def _git_blob_sha(content: bytes) -> str:
    """计算 git blob 对象的 SHA-1（与 git/trees 返回的 blob sha 逐字比对）。"""
    return hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()


def _subtree_kept(blobs: list[dict], exclude: dict) -> list[dict]:
    """内存白名单裁剪：按 exclude 的 mandatory/media 模式过滤 blob 清单。

    目录前缀（以 / 结尾）按路径前缀匹配；其余用 fnmatch。返回保留集。
    """
    pats = list(exclude.get("mandatory", [])) + list(exclude.get("media", []))
    if not pats:
        return blobs
    dirs = [p.rstrip("/") for p in pats if p.endswith("/")]
    files = [p for p in pats if not p.endswith("/")]
    kept = []
    for b in blobs:
        rel = b["path"]
        if any(rel == d or rel.startswith(d + "/") for d in dirs):
            continue
        if any(fnmatch.fnmatch(rel, p) for p in files):
            continue
        kept.append(b)
    return kept


def sync_subtree(src: dict, cfg: dict, *, force: bool = False, check_only: bool = False) -> str:
    """同步 monorepo 子目录源（三段式：tree API 识别 → 内存裁剪 → 逐 blob 下载校验 → 原地写入）。

    pinned_sha 用子树 tree SHA，故同一 monorepo 其它子目录变更不会误报本源漂移。
    全程原地操作，不建临时/暂存目录、不整包下载、不产生本地 .git。
    """
    repo = src["repo"]
    subpath = src["subpath"]
    local_dir = SKILL_ROOT / src["local_dir"]
    pinned = src.get("pinned_sha", "")

    # ① 识别：只取清单 + blob SHA/size（纯元数据，零文件内容）
    tree_url = (
        f"https://api.github.com/repos/{repo}/git/trees/{src['ref']}:{subpath}"
        f"?recursive=1"
    )
    tree = _api_get(tree_url)
    if tree is None or tree.get("truncated"):
        print(f"  [{src['id']}] 子树清单获取失败或被截断，跳过")
        return "failed"
    head = tree["sha"]
    blobs = [x for x in tree["tree"] if x["type"] == "blob"]
    size_total = sum(x.get("size", 0) for x in blobs)
    print(f"  [{src['id']}] 子树识别 {len(blobs)} 文件 / {size_total // 1024} KB, tree {head[:12]}")

    if not force and head == pinned and local_dir.is_dir():
        print(f"  [{src['id']}] 已是最新 (tree {head[:12]})")
        return "up-to-date"
    if check_only:
        print(f"  [{src['id']}] 需更新 (tree {pinned[:12]} -> {head[:12]})")
        return "stale"

    # ② 裁剪：内存白名单，先打印裁剪量，不联网不写盘
    exclude = cfg.get("exclude", {}).get(src["id"], {})
    kept = _subtree_kept(blobs, exclude)
    print(f"  [{src['id']}] 裁剪 {len(blobs) - len(kept)} 项, 保留 {len(kept)} 项")

    # ③ 下载：逐 blob 取内容 + git blob SHA 逐字校验，全部通过后才写盘
    payloads: dict[str, bytes] = {}
    for b in kept:
        blob = _api_get(f"https://api.github.com/repos/{repo}/git/blobs/{b['sha']}")
        if blob is None or blob.get("encoding") != "base64":
            print(f"  [{src['id']}] blob 下载失败: {b['path']}")
            return "failed"
        content = base64.b64decode(blob["content"])
        if _git_blob_sha(content) != b["sha"]:
            print(f"  [{src['id']}] blob 校验不符: {b['path']}")
            return "failed"
        payloads[b["path"]] = content

    # 原地原子写入：先删不再保留的旧文件，再逐文件覆盖写入
    # 保护发布 EXE（不在 tree 清单里、由 sync_release_exe 单独同步），避免被当成漂移删除。
    local_dir.mkdir(parents=True, exist_ok=True)
    keep_set = set(payloads)
    exe_glob = src.get("release", {}).get("exe_glob", "")
    for old in local_dir.rglob("*"):
        if old.is_file() and old.relative_to(local_dir).as_posix() not in keep_set:
            if exe_glob and fnmatch.fnmatch(old.name, exe_glob):
                continue
            old.unlink()
    for rel, content in payloads.items():
        target = local_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    # 源码快照指纹排除发布 EXE（EXE 由 release_sha256 独立管理，避免版本更新后 track 误报本地被改）。
    exe_glob = src.get("release", {}).get("exe_glob", "")
    fingerprint = _snapshot_fingerprint(local_dir, (exe_glob,) if exe_glob else ())
    updates = {
        "pinned_sha": head,
        "last_synced": str(date.today()),
        "snapshot_sha256": fingerprint,
    }
    commit_manifest(src, updates)
    file_count = len(payloads)
    append_synclog(
        f"| {date.today()} | {src['id']} | subtree/tree-api | {head[:12]} | {file_count} 文件 |"
    )
    print(f"  [{src['id']}] 完成 ({file_count} 文件, 逐 blob 校验通过)")
    return "synced"


def _parse_version_file(path: Path) -> dict | None:
    """解析项目自带的 version.txt（version/url/sha256/size 四行 key=value）。"""
    data: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or "=" not in line or line.startswith("#"):
                continue
            k, v = line.split("=", 1)
            data[k.strip().lower()] = v.strip()
    except OSError:
        return None
    if not all(k in data for k in ("version", "url", "sha256")):
        return None
    return data


def _latest_release_version(repo: str, tag_prefix: str) -> str | None:
    """从 releases 列表按 tag 前缀取最新版本号（去前缀），避免误取 monorepo 其它项目的 release。"""
    rels = _api_get(f"https://api.github.com/repos/{repo}/releases?per_page=30")
    if not isinstance(rels, list):
        return None
    versions = []
    for r in rels:
        tag = r.get("tag_name", "")
        if tag.startswith(tag_prefix) and not r.get("draft") and not r.get("prerelease"):
            ver = tag[len(tag_prefix):]
            if re.fullmatch(r"[0-9]+(\.[0-9]+)*", ver):
                versions.append(ver)
    if not versions:
        return None
    return max(versions, key=lambda v: tuple(int(x) for x in v.split(".")))


def _readme_release_repo(readme: Path) -> str | None:
    """从 README 的 Releases 链接解析 owner/repo，作为同步来源的一致性锚点。"""
    try:
        text = readme.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"https://github\.com/([^/\s]+)/([^/\s]+)/releases", text)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _sync_release_assets(src: dict, rel: dict, local_dir: Path, *, check_only: bool) -> str:
    """release-assets 模式：从最新 release 的 tag 取版本、SHA256SUMS.txt asset 取各架构 EXE 的
    SHA256，下载逐一校验后落盘。适用于无 version.txt、多架构 EXE、版本以 release tag 为准的仓库。
    """
    sid = src["id"]
    tag_prefix = rel.get("tag_prefix", "v")
    # ① 最新稳定 release（按 tag 前缀 + 版本号排序，排除 draft/prerelease）
    rels = _api_get(f"https://api.github.com/repos/{src['repo']}/releases?per_page=30")
    if not isinstance(rels, list):
        print(f"  [{sid}] 无法取得 releases 列表，跳过 EXE 同步")
        return "failed"
    candidates = []
    for r in rels:
        tag = r.get("tag_name", "")
        ver = tag[len(tag_prefix):] if tag.startswith(tag_prefix) else ""
        if ver and not r.get("draft") and not r.get("prerelease") \
                and re.fullmatch(r"[0-9]+(\.[0-9]+)*", ver):
            candidates.append((ver, r))
    if not candidates:
        print(f"  [{sid}] 未找到符合 tag 前缀 {tag_prefix} 的稳定 release")
        return "failed"
    version, latest = max(candidates, key=lambda x: tuple(int(n) for n in x[0].split(".")))
    assets = {a["name"]: a for a in latest.get("assets", [])}
    # ② SHA256SUMS asset：解析 filename -> sha256
    sum_name = rel.get("checksum_asset", "SHA256SUMS.txt")
    # asset 名可能带版本前缀（如 App-v1.2.3-SHA256SUMS.txt），按后缀匹配更稳
    sum_asset = assets.get(sum_name) or next(
        (a for n, a in assets.items() if n.endswith(sum_name)), None)
    if not sum_asset:
        print(f"  [{sid}] release 缺少 {sum_name}，跳过 EXE 同步")
        return "failed"
    req = urllib.request.Request(sum_asset["browser_download_url"],
                                 headers={"User-Agent": "pywebview-sync/1.0"})
    try:
        sums = {}
        for line in urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT).read().decode("utf-8", "replace").splitlines():
            parts = line.split()
            if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                sums[parts[-1]] = parts[0].lower()
    except Exception as e:
        print(f"  [{sid}] {sum_name} 下载/解析失败: {type(e).__name__}")
        return "failed"
    # ③ 逐架构：算文件名、取 URL、校验本地、下载落盘
    fmt = rel.get("exe_name_format", "{name}-v{version}-win-{arch}.exe")
    arches = rel.get("architectures", ["x64", "x86", "arm64"])
    names = [fmt.format(name=src["id"], version=version, arch=a) for a in arches]
    already = all((local_dir / n).is_file()
                  and hashlib.sha256((local_dir / n).read_bytes()).hexdigest() == sums.get(n, "")
                  for n in names if n in sums)
    if already and len([n for n in names if n in sums]) == len(names):
        print(f"  [{sid}] EXE 已是最新 (v{version}, {len(names)} 架构 SHA256 匹配)")
        return "up-to-date"
    if check_only:
        print(f"  [{sid}] EXE 需更新 -> v{version}")
        return "stale"
    synced, failed = [], []
    for name in names:
        want_sha = sums.get(name)
        asset = assets.get(name)
        if not want_sha or not asset:
            failed.append(name)
            print(f"  [{sid}] {name} 无 SHA256 或无 asset，跳过")
            continue
        req = urllib.request.Request(asset["browser_download_url"],
                                     headers={"User-Agent": "pywebview-sync/1.0"})
        try:
            data = urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT).read()
        except Exception as e:
            failed.append(name)
            print(f"  [{sid}] {name} 下载失败: {type(e).__name__}")
            continue
        if hashlib.sha256(data).hexdigest() != want_sha or not data.startswith(b"MZ"):
            failed.append(name)
            print(f"  [{sid}] {name} SHA256/PE 校验不符，丢弃")
            continue
        (local_dir / name).write_bytes(data)
        synced.append(name)
    # 删除旧版本 EXE（按 exe_glob，保留本版本）
    for old in local_dir.glob(rel.get("exe_glob", "")):
        if old.name not in names:
            old.unlink()
    ok = not failed
    if ok:
        commit_manifest(src, {"release": {**rel, "release_version": version,
                                          "release_sha256": ",".join(f"{n}:{sums[n]}" for n in names)}})
        append_synclog(f"| {date.today()} | {sid} | release-exe | v{version} | {len(synced)} 架构 |")
    print(f"  [{sid}] EXE {'同步完成' if ok else '部分失败'} (v{version}, {len(synced)}/{len(names)} 架构)")
    return "synced" if ok else "failed"


def sync_release_exe(src: dict, cfg: dict, *, check_only: bool = False) -> str:
    """同步项目的最新发布 EXE。version-file 模式（version.txt 清单）与
    release-assets 模式（最新 tag + SHA256SUMS.txt）按 release.mode 分流。"""
    rel = src.get("release")
    if not rel:
        return "skipped"
    if rel.get("mode") == "release-assets":
        return _sync_release_assets(src, rel, SKILL_ROOT / src["local_dir"], check_only=check_only)
    # 以下为 version-file 模式（原 median-browser 机制，保留兼容）
    sid = src["id"]
    local_dir = SKILL_ROOT / src["local_dir"]

    # ① README 一致性锚点：确认 README 引用的 releases repo 与 source 一致
    readme_repo = _readme_release_repo(local_dir / rel.get("readme", "README.md"))
    if readme_repo != src["repo"]:
        print(f"  [{sid}] README releases repo 不一致 ({readme_repo})，跳过 EXE 同步")
        return "failed"

    # ② version.txt 是项目自带权威清单（源码同步已落盘），拿 version/url/sha256/size
    vf = _parse_version_file(local_dir / rel["version_file"])
    if vf is None:
        print(f"  [{sid}] version.txt 缺失或字段不全，跳过 EXE 同步")
        return "failed"
    version, url, want_sha = vf["version"], vf["url"], vf["sha256"].lower()
    want_size = int(vf["size"]) if vf.get("size", "").isdigit() else None

    # ③ releases API 按 tag 前缀确认 version.txt 就是最新（防 version.txt 滞后）
    latest = _latest_release_version(src["repo"], rel["tag_prefix"])
    if latest is None:
        print(f"  [{sid}] 无法确认最新 release，跳过 EXE 同步")
        return "failed"
    if version != latest:
        print(f"  [{sid}] version.txt({version}) 落后于最新 release({latest})，等待源码同步")
        return "stale"

    # ④ 本地已有同版本且 SHA256 一致 → 跳过
    exe_name = f"dj.MedianBrowser-v{version}.exe"
    local_exe = local_dir / exe_name
    if local_exe.is_file():
        have_sha = hashlib.sha256(local_exe.read_bytes()).hexdigest()
        size_ok = (want_size is None or local_exe.stat().st_size == want_size)
        if have_sha == want_sha and size_ok:
            print(f"  [{sid}] EXE 已是最新 (v{version}, SHA256 匹配)")
            return "up-to-date"
    if check_only:
        print(f"  [{sid}] EXE 需更新 (v{rel.get('release_version', '?')} -> v{version})")
        return "stale"

    # ⑤ 下载（urls 来自 version.txt，仅接受 GitHub release 域名）
    if not url.startswith("https://github.com/") or "/releases/download/" not in url:
        print(f"  [{sid}] version.txt url 非 GitHub release 链接，拒绝下载")
        return "failed"
    print(f"  [{sid}] 下载 EXE v{version} ...")
    req = urllib.request.Request(url, headers={"User-Agent": "pywebview-sync/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=DOWNLOAD_TIMEOUT) as resp:
            data = resp.read()
    except Exception as e:
        print(f"  [{sid}] EXE 下载失败: {type(e).__name__}")
        return "failed"

    # ⑥ 校验 SHA256 + size + PE 头，全部通过才落盘
    if hashlib.sha256(data).hexdigest() != want_sha:
        print(f"  [{sid}] EXE SHA256 校验不符，丢弃")
        return "failed"
    if want_size is not None and len(data) != want_size:
        print(f"  [{sid}] EXE size 校验不符，丢弃")
        return "failed"
    if not data.startswith(b"MZ"):
        print(f"  [{sid}] EXE 非 PE 文件，丢弃")
        return "failed"

    # 先删本项目的旧版 EXE（按 exe_glob），再写新版
    for old in local_dir.glob(rel["exe_glob"]):
        if old.name != exe_name:
            old.unlink()
    local_exe.write_bytes(data)
    commit_manifest(src, {"release": {**rel, "release_version": version, "release_sha256": want_sha}})
    append_synclog(
        f"| {date.today()} | {sid} | release-exe | v{version} | {len(data)//1024} KB |"
    )
    print(f"  [{sid}] EXE 同步完成 (v{version}, {len(data)//1024} KB, SHA256 校验通过)")
    return "synced"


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
    # git 协议在网络受限/连接重置时不可靠；GitHub API 后备（同一事实源，token 由 _inject 注入）。
    d = _api_get(f"https://api.github.com/repos/{repo}/commits/{ref}")
    if isinstance(d, dict) and d.get("sha"):
        return d["sha"]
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


# ── 社区案例 scope：仅保留 pywebview 相关代码 ────────────────────────────────
# apply_exclude 是「黑名单」（整仓拉取后删垃圾），scope 是「白名单」（只留相关代码）。
# 判据两条，命中任一即保留：
#   1) 内容：文本源码（SCOPE_TEXT_EXTS）且内容命中 SCOPE_CONTENT_RE（pywebview 集成特征）
#   2) 路径：精确命中 scope.keep，或 fnmatch 命中 scope.keep_globs（研究文档引用的文件/目录）
# 其余一律删除：图片/视频/模型/exe/dll/无关文档/前端构建产物等不落盘。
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
SCOPE_MAX_SCAN_BYTES = 2 * 1024 * 1024  # 超过 2MB 的文本文件不参与内容匹配


def _prune_empty_dirs(stage: Path) -> None:
    """自底向上删除空目录（scope 裁剪后残留）。"""
    for d in sorted((p for p in stage.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try:
            if not any(d.iterdir()):
                d.rmdir()
        except OSError:
            pass


def apply_scope(stage: Path, scope: dict) -> tuple[int, int]:
    """按「pywebview 相关代码」白名单裁剪 stage。返回 (删除文件数, 释放字节数)。

    scope: {"keep": [精确相对路径...], "keep_globs": ["fnmatch 模式"...]}
    文本内容判据见 SCOPE_CONTENT_RE；二进制/媒体/超限文件不参与内容匹配。
    """
    if not scope:
        return 0, 0
    keep_exact = {p.replace("\\", "/") for p in scope.get("keep", [])}
    keep_globs = list(scope.get("keep_globs", []))

    removed = 0
    freed = 0
    for p in sorted(stage.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(stage).as_posix()
        if rel in keep_exact or any(fnmatch.fnmatch(rel, g) for g in keep_globs):
            continue
        ext = p.suffix.lower()
        if ext in SCOPE_TEXT_EXTS:
            try:
                size = p.stat().st_size
                if size <= SCOPE_MAX_SCAN_BYTES and SCOPE_CONTENT_RE.search(p.read_bytes()):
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


def _snapshot_fingerprint(stage: Path, exclude_globs: tuple[str, ...] = ()) -> str:
    """对 stage 下所有文件计算 SHA-256 指纹（文件名 + 全文件内容）。

    exclude_globs：要排除的文件名通配（如发布 EXE）。发布产物由 release 块的
    release_sha256 独立管理、版本随新发布变化；若算进源码快照指纹，EXE 一更新
    就会让本指纹与 manifest 失配，track 误报「本地被改」。故计算源码指纹时排除。

    口径：按相对路径排序，依次更新「posix 相对路径 + 文件完整字节」，不做截断，
    保证同目录同内容只有一个指纹；track_upstream.py 复用本函数，禁止另写一份。
    """
    h = hashlib.sha256()
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            if exclude_globs and any(fnmatch.fnmatch(p.name, g) for g in exclude_globs):
                continue
            rel = p.relative_to(stage).as_posix()
            h.update(rel.encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def _assert_unlocked(path: Path) -> None:
    """锁检查：目录内任一文件被占用即中止，不做破坏性删除。"""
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
        raise RuntimeError(f"存在被占用文件，中止删除（前 5 项）：{locked[:5]}")


def _recycle_to_bin(path: Path) -> None:
    """移入 Windows 回收站（FOF_ALLOWUNDO，可还原）；失败保留原路径并告警，绝不永久删除。"""
    if os.name != "nt":
        raise RuntimeError("回收站删除仅支持 Windows；已保留备份，不做永久删除")
    _assert_unlocked(path)
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT),
            ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
            ("fFlags", wintypes.UINT), ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
        ]

    FO_DELETE = 3
    FOF_SILENT = 0x0004
    FOF_NOCONFIRMATION = 0x0010
    FOF_ALLOWUNDO = 0x0040
    FOF_NOERRORUI = 0x0400
    op = SHFILEOPSTRUCTW(
        None, FO_DELETE, str(path.resolve()) + "\0\0", None,
        FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI,
        False, None, None,
    )
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if rc != 0 or bool(op.fAnyOperationsAborted) or path.exists():
        print(f"    [警告] 备份未能移入回收站（rc={rc}），已原地保留：{path}")
        raise RuntimeError(f"回收站删除未完成 rc={rc}: {path}")


def _assert_clean_workspace() -> None:
    """脏工作区守卫：技能目录存在未提交变更时，同步前中止，避免覆盖用户自研修改。"""
    if not (SKILL_ROOT / ".git").exists():
        return
    p = subprocess.run(
        ["git", "status", "--porcelain"], cwd=str(SKILL_ROOT),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if p.returncode != 0:
        print(f"    [警告] 无法读取 git 工作区状态（rc={p.returncode}），为安全起见中止同步")
        raise RuntimeError("git 工作区状态不可判定")
    dirty = [line for line in p.stdout.splitlines() if line.strip()]
    if dirty:
        print(f"    [中止] 技能目录有 {len(dirty)} 项未提交变更，请先提交或还原后再同步；"
              "确需强行同步可追加 --allow-dirty")
        raise RuntimeError(f"dirty workspace: {len(dirty)} changes")


def atomic_replace(stage: Path, target: Path) -> None:
    """原子替换：备份旧 target → 移动 stage 到 target → 失败回滚 → 备份移入回收站。

    备份清理遵守「只读扫描 → 锁检查 → 回收站（可还原）」纪律，不使用 shutil.rmtree
    永久删除；若回收站删除失败则保留备份路径并告警，由用户自行处置。非 Windows
    平台没有 Windows 回收站语义，备份保留在原位（`.old-*`）并提示手工清理。
    """
    target = target.resolve()
    if target.exists():
        backup = target.parent / f".{target.name}.old-{uuid.uuid4().hex[:8]}"
        shutil.move(str(target), str(backup))
        try:
            shutil.copytree(stage, target)
        except Exception:
            if target.exists():
                if os.name == "nt":
                    _recycle_to_bin(target)
                else:
                    shutil.rmtree(target, ignore_errors=True)  # 半成品副本，非备份
            shutil.move(str(backup), str(target))
            raise
        if os.name == "nt":
            _recycle_to_bin(backup)
        else:
            print(f"    [提示] 非 Windows 平台不移入回收站，备份保留：{backup}（确认无误后可手工删除）")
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

    if not force and head == pinned and local_dir.is_dir():
        print(f"  [{src['id']}] 已是最新 ({head[:12]})")
        return "up-to-date"

    print(f"  [{src['id']}] {pinned[:12]} -> {head[:12]}")
    if check_only:
        # 检测到远端有更新：必须返回 stale，与 sync_subtree 口径一致。
        # 曾误返回 up-to-date，导致 --check 汇总显示 = up-to-date 与检测行矛盾。
        return "stale"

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

    # 社区案例：再按 scope 白名单只留 pywebview 相关代码（不拉整个项目）
    scope_cfg = cfg.get("scope", {}).get(src["id"], {})
    if scope_cfg:
        removed, freed = apply_scope(stage, scope_cfg)
        left = sum(1 for p in stage.rglob("*") if p.is_file())
        print(f"  [{src['id']}] scope 裁剪 {removed} 项 ({freed // 1024} KB)，保留 {left} 个 pywebview 相关文件")
        if left == 0:
            print(f"  [{src['id']}] scope 裁剪后为空，中止（防止空快照替换）")
            shutil.rmtree(stage, ignore_errors=True)
            return "failed"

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
    _inject_github_token()
    parser = argparse.ArgumentParser(description="pywebview 技能上游同步")
    parser.add_argument("--check", action="store_true", help="仅检测，不替换")
    parser.add_argument("--force", nargs="+", metavar="ID", help="强制重拉指定 source")
    parser.add_argument("--allow-dirty", action="store_true",
                        help="允许在技能目录存在未提交变更时继续同步（默认守卫中止）")
    args = parser.parse_args()

    if not args.check and not args.allow_dirty:
        _assert_clean_workspace()

    cfg = load_manifest()
    force_ids = set(args.force) if args.force else None

    print(f"pywebview 上游同步 ({'检测模式' if args.check else '同步模式'})")
    print("=" * 50)

    results = []
    for src in cfg["sources"]:
        src_id = src.get("id", "")
        if force_ids and src_id not in force_ids:
            continue
        if src.get("subpath"):
            status = sync_subtree(src, cfg, force=bool(force_ids), check_only=args.check)
        else:
            status = sync_one(src, cfg, force=bool(force_ids), check_only=args.check)
        results.append((src_id, status))
        # 发布 EXE 同步作为后置步骤，两种通道皆可配 release。
        # version-file 模式 check_only 需 version.txt 已落盘；release-assets 模式不依赖本地文件。
        if src.get("release"):
            vf = src["release"].get("version_file")
            ready = src["release"].get("mode") == "release-assets" or not args.check \
                or (vf and (SKILL_ROOT / src["local_dir"] / vf).is_file())
            if ready:
                exe_status = sync_release_exe(src, cfg, check_only=args.check)
                results.append((f"{src_id}-exe", exe_status))

    print("=" * 50)
    for sid, st in results:
        icon = {"synced": "V", "up-to-date": "=", "stale": "^", "failed": "X"}.get(st, "?")
        print(f"  {icon} {sid}: {st}")

    if any(st == "failed" for _, st in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
