# -*- coding: utf-8 -*-
"""MC Lite 启动器更新检查与下载（v1.10.0）

设计要点：
1. 多源检查。两个源同时发起，谁先返回有效数据用谁：
   - Cloudflare Worker（mclite.workers.dev）：海外网络稳定，且是我们自己的后端
   - GitHub Releases API：国内装有加速工具的机器可用，也是版本信息的事实源
   两个源返回的数据结构不同，统一归一化成 check_latest() 的输出。
2. 版本比较用简单的 (major, minor, patch) 元组，拒绝按字符串比（"1.10" > "1.9" 必须正确）。
3. 下载分块进行，回调进度；完成后可选 SHA256 校验（Release 资产 digest 来自 GitHub API）。
4. 全部走标准库 urllib，不引依赖，保证 PyInstaller 单文件体积不增。
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.request
import urllib.error

from . import __version__

REPO = "lingpanrui/mc-lite-launcher"
WORKER_BASE = "https://mclite-backend.mclite.workers.dev"
# 注意：不能用 releases/latest —— 仓库里桌面(v*)/安卓(android-*)两条产品线共用
# 一个 latest 指针，谁后发谁抢占；必须拉列表后按桌面 tag 规范过滤。
GITHUB_API = "https://api.github.com/repos/%s/releases?per_page=15" % REPO

# 四个源并发，谁先返回有效数据用谁：
# - worker：我们自己的后端，海外稳定
# - jsdelivr/jsdelivr2：读仓库 main 的 version.json，国内可达性最好的免费 CDN（双域名互备）
# - github：Release API，版本信息的事实源
SOURCES = (
    ("worker", WORKER_BASE + "/api/version?platform=desktop"),
    ("jsdelivr", "https://cdn.jsdelivr.net/gh/%s@main/version.json" % REPO),
    ("jsdelivr2", "https://fastly.jsdelivr.net/gh/%s@main/version.json" % REPO),
    ("github", GITHUB_API),
)

_UA = "MCLite-launcher/%s (+update-check)" % __version__


def parse_version(v):
    """'v1.10.0' / '1.10.0' / '1.10.0-beta2' -> (1, 10, 0)。解析失败返回 None。"""
    if not v:
        return None
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(v))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def is_newer(remote, local):
    rv = parse_version(remote)
    lv = parse_version(local)
    if rv is None or lv is None:
        return False
    return rv > lv


def _http_get(url, timeout, accept="application/json"):
    req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read()


def _normalize_worker(data):
    """Worker /api/version 的 JSON -> 统一结构"""
    dl = data.get("download") or {}
    return {
        "version": (data.get("version") or "").strip(),
        "tag": data.get("tag") or "",
        "notes": (data.get("notes") or "").strip(),
        "published_at": data.get("published_at") or "",
        "name": dl.get("name") or "",
        "url": dl.get("url") or "",
        "size": dl.get("size") or 0,
        "sha256": (dl.get("sha256") or "").lower() or None,
    }


def _normalize_github_list(data):
    """GitHub releases 列表 -> 统一结构。过滤：非 draft/prerelease、
    tag 匹配桌面规范 vX.Y.Z（跳过 android-* 产品线）、含 .exe 资产。"""
    if not isinstance(data, list):
        return None
    for rel in data:
        if not isinstance(rel, dict):
            continue
        if rel.get("draft") or rel.get("prerelease"):
            continue
        tag = rel.get("tag_name") or ""
        if not re.match(r"^v\d+\.\d+\.\d+$", tag):
            continue  # 桌面版 tag 是 vX.Y.Z 形态；android-* 跳过
        info = _normalize_github(rel)
        if info["version"] and info["url"]:
            return info
    return None


def _normalize_github(data):
    """单个 release 的 JSON -> 统一结构（找 .exe 资产）"""
    assets = data.get("assets") or []
    dl = {}
    for a in assets:
        name = (a.get("name") or "")
        if name.lower().endswith(".exe") and not dl:
            dl = {
                "name": name,
                "url": a.get("browser_download_url") or "",
                "size": a.get("size") or 0,
                "sha256": ((a.get("digest") or "").replace("sha256:", "") or "").lower() or None,
            }
    return {
        "version": re.sub(r"^v", "", (data.get("tag_name") or data.get("name") or "")).strip(),
        "tag": data.get("tag_name") or "",
        "notes": (data.get("body") or "").strip(),
        "published_at": data.get("published_at") or "",
        "name": dl.get("name") or "",
        "url": dl.get("url") or "",
        "size": dl.get("size") or 0,
        "sha256": dl.get("sha256"),
    }


def check_latest(timeout=8, local_version=None, settle=3.5):
    """并发查询四个源，返回 (info, source) 或 (None, error)。

    v1.10.x 起不再"谁先返回用谁"：jsDelivr 对 @main 有约 12h 缓存，会拿旧版本的
    version.json 抢先返回。现在收集所有在 settle 秒内成功的结果，取版本号最大的一个；
    若已知本地版本且某个源已报出更新的版本，立刻返回，不再空等。

    info 字段：version/tag/notes/published_at/name/url/size/sha256。
    """
    collected = []            # [(info, source)]
    lock = threading.Lock()
    first_ok = threading.Event()
    done = [0]
    total = len(SOURCES)

    def worker(name, url):
        try:
            status, body = _http_get(url, timeout)
            if status != 200:
                raise RuntimeError("HTTP %d" % status)
            data = json.loads(body.decode("utf-8", "replace"))
            if name == "github":
                info = _normalize_github_list(data)
                if info is None:
                    raise RuntimeError("列表中无桌面版 release")
            else:
                # worker / jsDelivr：同一份自定义 JSON 格式（version.json）
                if not data.get("ok"):
                    raise RuntimeError(data.get("error") or "bad payload")
                info = _normalize_worker(data)
            if not info["version"] or not info["url"]:
                raise RuntimeError("响应缺少版本或下载地址")
            with lock:
                collected.append((info, name))
            first_ok.set()
        except Exception:
            pass
        finally:
            with lock:
                done[0] += 1

    threads = [threading.Thread(target=worker, args=(n, u), daemon=True) for n, u in SOURCES]
    for th in threads:
        th.start()

    # 等到"有结果 + 源都已返回"或"第一个结果之后过了 settle 秒"或超时
    start = time.time()
    first_at = None
    while time.time() - start < timeout:
        with lock:
            n_ok = len(collected)
            n_done = done[0]
        if n_ok:
            if first_at is None:
                first_at = time.time()
            if n_done >= total:
                break
            # 已经拿到"比本地新"的版本就不必再等
            if local_version:
                with lock:
                    if any(is_newer(i["version"], local_version) for i, _ in collected):
                        break
            if time.time() - first_at >= settle:
                break
        time.sleep(0.1)

    with lock:
        snapshot = list(collected)
    if not snapshot:
        return None, "所有源都不可用"

    # 版本号最大的胜出；同版本时优先 GitHub（版本信息的事实源）
    def key(item):
        ver = parse_version(item[0]["version"]) or (0, 0, 0)
        pref = 1 if item[1] == "github" else 0
        return (ver, pref)

    best_info, best_src = max(snapshot, key=key)
    return best_info, best_src



def download_urls(info):
    """下载地址的多源顺序：GitHub 直链优先（国内加速工具通常只加速 GitHub），Worker 代理兜底。"""
    urls = []
    if info.get("url"):
        urls.append(("github", info["url"]))
    urls.append(("worker", WORKER_BASE + "/api/download?platform=desktop"))
    return urls


def download(url, dest, progress_cb=None, cancel_flag=None, timeout=30):
    """分块下载到 dest（先写 .part 再改名）。返回 (ok, err)。

    progress_cb(done_bytes, total_bytes)；cancel_flag() 返回 True 表示取消。
    """
    part = dest + ".part"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(part, "wb") as f:
                while True:
                    if cancel_flag and cancel_flag():
                        raise RuntimeError("用户取消")
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress_cb:
                        progress_cb(done, total)
        if os.path.exists(dest):
            os.remove(dest)
        os.replace(part, dest)
        return True, ""
    except Exception as e:
        try:
            if os.path.exists(part):
                os.remove(part)
        except Exception:
            pass
        return False, str(e)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha256(path, expect):
    if not expect:
        return None  # 没有参考值，无法校验
    try:
        return sha256_file(path).lower() == expect.lower()
    except Exception:
        return False
