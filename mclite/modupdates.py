# -*- coding: utf-8 -*-
"""模组更新检查（对标 GDLauncher / Modrinth App 的自动更新）

原理：扫描实例 mods 目录里的 .jar，算 SHA1，调 Modrinth 官方
POST /v2/version_files 批量反查这些文件对应的最新版本。
- 查不到的（非 Modrinth 来源 / 本地改名）直接跳过，不报错；
- 只做「检查 + 给出下载地址」，不自动覆盖，更新动作由用户确认。
"""
import hashlib
import json
import os
import urllib.request

from . import util

API = "https://api.modrinth.com/v2/version_files"
UA = "MCLite/1.14 (Minecraft Launcher; Windows)"


def _sha1(path, buf=1 << 20):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(buf), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_mods(game_dir):
    """返回 [(文件名, 绝对路径, sha1)]，只扫 mods 顶层 jar（不递归，避免误扫子目录）"""
    d = os.path.join(game_dir, "mods")
    out = []
    try:
        for fn in sorted(os.listdir(d)):
            if not fn.lower().endswith(".jar"):
                continue
            p = os.path.join(d, fn)
            if not os.path.isfile(p):
                continue
            try:
                out.append((fn, p, _sha1(p)))
            except Exception:
                continue
    except Exception:
        return []
    return out


def check_updates(game_dir, timeout=30):
    """返回更新列表：[{file, sha1, name, current, latest, version_id, url, size}]"""
    mods = scan_mods(game_dir)
    if not mods:
        return []
    payload = json.dumps({"hashes": [m[2] for m in mods], "algorithm": "sha1"}).encode("utf-8")
    req = urllib.request.Request(
        API, data=payload, method="POST",
        headers={"User-Agent": UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        return []
    by_hash = {m[2]: m for m in mods}
    updates = []
    for sha, ver in data.items():
        if sha not in by_hash or not isinstance(ver, dict):
            continue
        fn, path, _h = by_hash[sha]
        files = ver.get("files") or []
        primary = next((f for f in files if f.get("primary")), files[0] if files else None)
        if not primary:
            continue
        updates.append({
            "file": fn,
            "path": path,
            "sha1": sha,
            "name": ver.get("name") or fn,
            "latest": ver.get("version_number") or "",
            "version_id": ver.get("id") or "",
            "url": primary.get("url") or "",
            "size": int(primary.get("size") or 0),
        })
    updates.sort(key=lambda u: u["file"].lower())
    return updates


def download_update(item, dest_dir, on_progress=None):
    """下载更新文件到 mods 目录（文件名用 Modrinth 给的 filename），返回目标路径"""
    if not item.get("url"):
        raise ValueError("没有下载地址")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, item.get("filename") or os.path.basename(item["url"]))
    util.download_file(item["url"], dest, expected_sha1=item.get("sha1") or None,
                       on_bytes=on_progress, retries=3, timeout=60, desc=item.get("name", ""))
    return dest