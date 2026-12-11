# -*- coding: utf-8 -*-
"""游戏时长统计：记录每次启动的起止时间，累计总时长与各版本时长。

数据落在数据目录的 playtime.json：
    {"total": 12345.6, "versions": {"1.20.1": 1234.5}, "sessions": [{...}], "since": {...}}

写入走 util.write_json（原子替换），异常一律吞掉——统计失败绝不能影响启动。
"""
import os
import time

from . import util

MAX_SESSIONS = 300
_SINCE = {}  # vid -> 开始时间戳（内存态，进程退出时丢失也无所谓）


def _path(cfg):
    try:
        root = util.app_root()
        os.makedirs(root, exist_ok=True)
    except Exception:
        root = os.getcwd()
    return os.path.join(root, "playtime.json")


def _load(cfg):
    data = util.read_json(_path(cfg), {}) or {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("total", 0.0)
    data.setdefault("versions", {})
    data.setdefault("sessions", [])
    return data


def _save(cfg, data):
    try:
        util.write_json(_path(cfg), data)
    except Exception:
        pass


def start(cfg, vid):
    """记下本次启动时间（覆盖未收尾的上一次，避免脚本退出后时长虚高）"""
    _SINCE[vid] = time.time()


def end(cfg, vid, exit_code=0):
    """结算本次时长；没有 start 记录时返回 0"""
    began = _SINCE.pop(vid, None)
    if not began:
        return 0
    seconds = max(0.0, time.time() - began)
    # 少于 10 秒按误触处理，不计入统计
    if seconds < 10:
        return 0
    data = _load(cfg)
    data["total"] = float(data.get("total") or 0) + seconds
    versions = data.get("versions") or {}
    versions[vid] = float(versions.get(vid) or 0) + seconds
    data["versions"] = versions
    sessions = data.get("sessions") or []
    sessions.append({"vid": vid, "start": int(began), "seconds": round(seconds, 1),
                     "exit": int(exit_code or 0)})
    data["sessions"] = sessions[-MAX_SESSIONS:]
    _save(cfg, data)
    return seconds


def total(cfg):
    return float(_load(cfg).get("total") or 0)


def version_total(cfg, vid):
    return float((_load(cfg).get("versions") or {}).get(vid) or 0)


def sessions(cfg, limit=20):
    return (_load(cfg).get("sessions") or [])[-limit:][::-1]


def fmt(seconds):
    """秒 → 人类可读：<1h 显示分钟，<100h 显示 x.x 小时，再往上显示小时+天"""
    s = int(seconds or 0)
    if s < 60:
        return "%d 秒" % s
    if s < 3600:
        return "%d 分钟" % (s // 60)
    hours = s / 3600.0
    if hours < 100:
        return "%.1f 小时" % hours
    return "%.1f 小时" % hours