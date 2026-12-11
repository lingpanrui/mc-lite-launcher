# -*- coding: utf-8 -*-
"""Modrinth 内容检索与下载（模组 / 光影 / 资源包 / 整合包）"""
import json
import os
import urllib.parse

from . import util

API = "https://api.modrinth.com/v2"
# 国内镜像（MCIM）：接口结构一致，只需换域名；官方不可达时自动回退
MIRROR_API = "https://mod.mcimirror.top/modrinth/v2"
API_BASES = (MIRROR_API, API)

PROJECT_TYPES = {
    "mod": "模组",
    "shader": "光影",
    "resourcepack": "资源包",
    "modpack": "整合包",
    "datapack": "数据包",
}

# Modrinth 项目页 URL 前缀
_TYPE_SEGMENT = {
    "mod": "mod",
    "shader": "shader",
    "resourcepack": "resourcepack",
    "modpack": "modpack",
    "datapack": "datapack",
}


def project_url(project_type, slug):
    """根据 slug 拼出 Modrinth 项目页网址"""
    seg = _TYPE_SEGMENT.get(project_type or "mod", "mod")
    return "https://modrinth.com/%s/%s" % (seg, slug)

LOADERS = ["fabric", "quilt", "forge", "neoforge"]


def _get(path, params=None):
    """依次尝试镜像与官方域名，首个成功者返回"""
    qs = ""
    if params:
        qs = "?" + urllib.parse.urlencode(params, doseq=True)
    last = None
    for base in API_BASES:
        try:
            return util.http_json(base + path + qs, timeout=18)
        except Exception as e:  # 官方被墙时几乎必然超时，直接换镜像
            last = e
    raise last


def search(query="", project_type=None, loader=None, game_version=None, limit=20, offset=0, sort="relevance"):
    facets = []
    if project_type:
        facets.append(["project_type:%s" % project_type])
    if loader:
        facets.append(["categories:%s" % loader])
    if game_version:
        facets.append(["versions:%s" % game_version])
    params = {"limit": limit, "offset": offset, "index": sort}
    if query:
        params["query"] = query
    if facets:
        params["facets"] = json.dumps(facets)
    data = _get("/search", params)
    return data.get("hits", []), data.get("total_hits", 0)


def get_versions(project_id, game_version=None, loader=None, limit=None, offset=None):
    params = {}
    if game_version:
        params["game_versions"] = json.dumps([game_version])
    if loader:
        params["loaders"] = json.dumps([loader])
    if limit:
        params["limit"] = int(limit)
    if offset:
        params["offset"] = int(offset)
    return _get("/project/%s/version" % project_id, params) or []


def get_all_versions(project_id, page=100, cap=100):
    """翻页取回一个项目的全部版本（去重），用于详情页展示完整版本列表。"""
    out, seen = [], set()
    off = 0
    while len(out) < cap:
        try:
            chunk = get_versions(project_id, limit=page, offset=off)
        except Exception:
            if out:
                break
            raise
        if not chunk:
            break
        for v in chunk:
            vid = v.get("id") or v.get("version_number")
            if vid in seen:
                continue
            seen.add(vid)
            out.append(v)
        if len(chunk) < page:
            break
        off += page
    return out


def get_version(version_id):
    return _get("/version/%s" % version_id)


def primary_file(version):
    files = version.get("files") or []
    if not files:
        return None
    for f in files:
        if f.get("primary"):
            return f
    return files[0]


def _download_file_entry(entry, folder, status=None):
    status = status or (lambda s: None)
    os.makedirs(folder, exist_ok=True)
    dest = os.path.join(folder, entry["filename"])
    expected = (entry.get("hashes") or {}).get("sha1")
    if util.file_ok(dest, entry.get("size"), expected):
        status("已存在，跳过 %s" % entry["filename"])
        return dest, False
    status("下载 %s" % entry["filename"])
    util.download_file(entry["url"], dest, expected_sha1=expected, desc=entry["filename"])
    return dest, True


def download_project(project_id, folder, game_version=None, loader=None, status=None,
                     with_deps=True, report=None):
    """下载项目主文件（默认自动补齐必需前置，递归到前置的前置），返回 [(名称, 文件路径)]"""
    status = status or (lambda s: None)
    versions = get_versions(project_id, game_version, loader)
    if not versions:
        raise ValueError("没有找到匹配 %s%s 的版本" % (game_version or "任意游戏版本", (" / " + loader) if loader else ""))
    return install_version(versions[0], folder, game_version, loader,
                           status=status, with_deps=with_deps, report=report)


# ================================================================ 安装时自动匹配前置
PLATFORM_IDS = {
    "minecraft", "java", "fabricloader", "fabric-loader", "fabric", "forge", "neoforge",
    "fml", "quilt_loader", "quilt-loader", "quilt", "minecraftforge",
}


def _norm_id(mid):
    return str(mid or "").lower().replace("-", "").replace("_", "").strip()


def jar_ids(path):
    """读 jar 自己声明的 mod id（读不出返回空集合，不抛异常）。"""
    from . import localcontent
    try:
        return set(localcontent.detect_mod_info(path).get("ids") or [])
    except Exception:
        return set()


def mods_ids(folder):
    """扫目录里所有 jar（含 .jar.disabled）提供的 mod id，用于判断前置是否已在。"""
    out = set()
    try:
        names = os.listdir(folder)
    except Exception:
        return out
    for n in names:
        low = n.lower()
        if low.endswith(".jar") or low.endswith(".jar.disabled"):
            out |= jar_ids(os.path.join(folder, n))
    return out


def _project_info(pid, cache):
    pid = str(pid)
    if pid in cache:
        return cache[pid]
    try:
        info = _get("/project/%s" % pid)
        if not isinstance(info, dict):
            info = {}
    except Exception:
        info = {}
    cache[pid] = info
    return info


def _resolve_dep(dep, game_version, loader):
    """把一个 required 依赖解析成具体版本 dict；解析不到返回 None。"""
    try:
        if dep.get("version_id"):
            v = get_version(dep["version_id"])
            if isinstance(v, dict) and v.get("files"):
                return v
        pid = dep.get("project_id")
        if not pid:
            return None
        vs = get_versions(pid, game_version, loader) or []
        if not vs:
            vs = get_versions(pid, game_version, None) or []
        return vs[0] if vs else None
    except Exception:
        return None


def install_version(version, folder, game_version=None, loader=None, status=None,
                    with_deps=True, max_depth=4, report=None):
    """下载指定版本主文件，并递归补齐它的必需前置。

    - 前置已存在（mods/ 里已有提供同一 mod id 的 jar，含 .disabled）→ 跳过，不重复落盘
    - 递归 depth<=max_depth，覆盖「前置的前置」
    - 已装 id 集合会随本轮安装增长，同一前置不会被两个模组重复装
    - 平台依赖（minecraft / java / 加载器自身）不处理

    report 若传入 dict，会被填充 deps / skipped / failed 统计供 UI 提示。
    返回 [(名称, 文件路径)]（含前置）。
    """
    status = status or (lambda s: None)
    report = report if report is not None else {}
    report.setdefault("deps", 0)
    report.setdefault("skipped", 0)
    report.setdefault("failed", [])
    report.setdefault("dup_removed", 0)

    entry = primary_file(version)
    if not entry:
        raise ValueError("该版本没有可下载文件")
    saved = []
    dest, _ = _download_file_entry(entry, folder, status)
    saved.append((version.get("name") or entry["filename"], dest))

    if not with_deps:
        return saved

    have = mods_ids(folder)
    saved += _install_deps(version, folder, game_version, loader, status, have,
                           max_depth, report)
    return saved


def _install_deps(version, folder, game_version, loader, status, have, max_depth, report):
    """广度优先递归安装 required 依赖。"""
    saved = []
    visited = set()
    proj_cache = {}
    queue = [(version.get("dependencies") or [], 1)]

    while queue:
        deps, depth = queue.pop(0)
        for dep in deps:
            if not isinstance(dep, dict) or dep.get("dependency_type") != "required":
                continue
            if dep.get("version_id") in visited:
                continue
            key = dep.get("version_id") or dep.get("project_id")
            if not key or key in visited:
                continue
            visited.add(key)

            pid = dep.get("project_id")
            # 平台依赖不装
            if pid and _norm_id(pid) in {_norm_id(x) for x in PLATFORM_IDS}:
                continue

            # 前置已在 mods/ 里 → 跳过（避免同 id 出现两份）
            slug = ""
            if pid:
                slug = str(_project_info(pid, proj_cache).get("slug") or "")
            if slug and _norm_id(slug) in {_norm_id(x) for x in have}:
                report["skipped"] += 1
                status("前置 %s 已存在，跳过" % (slug or pid))
                continue

            dv = _resolve_dep(dep, game_version, loader)
            if not dv:
                name = slug or pid or key
                report["failed"].append(name)
                status("前置 %s 解析失败，未安装" % name)
                continue
            de = primary_file(dv)
            if not de:
                name = slug or pid or key
                report["failed"].append(name)
                continue

            try:
                status("安装前置 %s" % (dv.get("version_number") or de["filename"]))
                p, _ = _download_file_entry(de, folder, status)
            except Exception as e:
                report["failed"].append(slug or pid or key)
                status("前置下载失败：%s" % e)
                continue

            ids = jar_ids(p)
            clash = {_norm_id(x) for x in ids} & {_norm_id(x) for x in have}
            if ids and clash:
                # 下错了 / 已有同 id 的另一份 → 删掉刚下的，保持 mods 干净
                try:
                    os.remove(p)
                except Exception:
                    pass
                report["dup_removed"] += 1
                report["skipped"] += 1
                status("前置 %s 与已有模组重复，已跳过" % (slug or pid or key))
                continue

            have |= ids
            report["deps"] += 1
            saved.append((dv.get("name") or de["filename"], p))

            if depth < max_depth:
                queue.append((dv.get("dependencies") or [], depth + 1))
    return saved


def download_pack(project_id, game_dir, game_version=None, loader=None, status=None):
    versions = get_versions(project_id, game_version, loader)
    if not versions:
        raise ValueError("没有匹配的整合包版本")
    entry = primary_file(versions[0])
    if not entry:
        raise ValueError("整合包没有可下载文件")
    pack_dir = os.path.join(game_dir, "modpacks")
    dest, _ = _download_file_entry(entry, pack_dir, status)
    return dest

