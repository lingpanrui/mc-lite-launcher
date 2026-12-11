# -*- coding: utf-8 -*-
"""功能投票（v1.10.0：真实后端）

数据链路：
- 服务器：Supabase（项目 mclite-vote，ap-southeast-2），Postgres + RPC，一人一票按匿名 cid 判重
- 本地缓存：%APPDATA%\\MCLite\\poll_votes.json 只缓存"最后一次成功拉取的服务端数据 + 我投过的选项"，
  用于离线时展示，不再包含任何模拟 seed 票数
- cid：客户端首次启动随机生成，写入 config.json（匿名，不关联任何账号/硬件）

网络说明：
- Supabase 域名国内可达，但 TLS 握手偶发丢包（实测约 2/10 次握手超时），因此每个请求都带短超时重试
- 所有请求失败时界面明确显示"无法连接投票服务器"，不伪造离线票数
"""
import json
import os
import secrets
import socket
import threading
import time

from . import __version__ as _VER
from . import util

HOST = "hdchodtififxtpcalrov.supabase.co"
BASE = "https://" + HOST + "/rest/v1/rpc"

# 该域名解析到两台 Cloudflare 边缘机器；实测国内到 104.18.38.10 稳定，另一台偶发握手超时
HOST_IP_PRIMARY = "104.18.38.10"
HOST_IP_SECONDARY = "172.64.149.246"


# Supabase 的 publishable/anon key 是公开密钥，配合 RLS 只能调白名单 RPC
ANON_KEY = (
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
    "eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhkY2hvZHRpZmlmeHRwY2Fscm92Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTU4OTYzNjcsImV4cCI6MjExMTQ3MjM2N30."
    "tecoyG12yTZyok2TFEjO9B0xEqZsLn2mwdLqyTBlv5U"
)


# 覆盖启动器现有的全部功能，外加两个待做的新功能（服务端），共 17 项。
# 顺序只用于票数持平时占位，真实排序由票数决定；必须与服务端白名单保持一致。
FEATURES = [
    "version",      # 版本管理
    "loader",       # Forge / NeoForge 安装
    "instance",     # 实例管理
    "launch",       # 一键启动
    "memory",       # 内存与 JVM 参数
    "download",     # 下载加速与完整性校验
    "modpack",      # 整合包
    "mod",          # 模组
    "shader",       # 光影
    "resource",     # 资源包
    "datapack",     # 数据包
    "tunnel",       # 联机
    "account",      # 账号
    "i18n",         # 多语言
    "update",       # 自动更新
    "server_java",  # 启动 Java 服务端（待做）
    "server_be",    # 启动基岩版服务器（待做）
]

PATH = os.path.join(util.app_root(), "poll_votes.json")

_lock = threading.RLock()
_state_cache = None  # 内存态：最近一次的服务端数据
_online = None       # None=未知, True/False
_last_refresh = 0
_last_error = ""


# ---------------------------------------------------------------- 基础

def client_id():
    """匿名客户端 ID：生成一次后持久化在 config.json"""
    cfg = util.load_config()
    cid = cfg.get("client_id")
    if not cid or not isinstance(cid, str) or len(cid) < 16:
        cid = secrets.token_hex(16)
        cfg["client_id"] = cid
        util.save_config(cfg)
    return cid


SCHEMA = 2  # v1.10.0 真实后端数据；v1（seed 假票）一律作废


def _default_state():
    return {
        "schema": SCHEMA,
        "counts": {k: 0 for k in FEATURES},
        "mine": [],
        "updated": 0,
        "online": False,
        "error": "",
    }


def _normalize(data):
    state = _default_state()
    counts = data.get("counts") or {}
    for k in FEATURES:
        try:
            state["counts"][k] = max(0, int(counts.get(k, 0)))
        except Exception:
            state["counts"][k] = 0
    mine = data.get("mine") or []
    state["mine"] = [m for m in mine if m in FEATURES]
    try:
        state["updated"] = int(data.get("updated") or 0)
    except Exception:
        state["updated"] = 0
    state["online"] = bool(data.get("online"))
    state["error"] = str(data.get("error") or "")
    state["schema"] = SCHEMA
    return state


def _load_disk():
    """读磁盘缓存；旧版（seed 假票时代，无 schema=2）一律作废重置。"""
    raw = util.read_json(PATH, None)
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        return _default_state()
    return _normalize(raw)


def _save(data):
    util.write_json(PATH, data)


def state():
    """同步读取（内存缓存 -> 磁盘缓存）。绝不阻塞 UI。"""
    global _state_cache
    with _lock:
        if _state_cache is not None:
            return dict(_state_cache)
        _state_cache = _load_disk()
        return dict(_state_cache)


# ---------------------------------------------------------------- HTTP

def _rpc_once(path, data, headers, timeout, ip):
    """向指定 IP 发一次 RPC；TLS 按 HOST 校验证书，SNI 与 Host 头都保持正确。"""
    import http.client
    import ssl

    ctx = ssl.create_default_context()

    class _Conn(http.client.HTTPSConnection):
        def __init__(self):
            super().__init__(HOST, 443, timeout=timeout, context=ctx)
            self._ip = ip
            self._ctx = ctx

        def connect(self):
            if self._ip:
                self.sock = socket.create_connection((self._ip, self.port), self.timeout)
                self.sock = self._ctx.wrap_socket(self.sock, server_hostname=self.host)
            else:  # 正常 DNS 解析
                super().connect()

    conn = _Conn()
    try:
        conn.request("POST", path, body=data, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, raw
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _api(fn, body, timeout=6, attempts=3):
    """调用 Supabase RPC。

    国内到 Cloudflare 的两个边缘 IP 质量差异明显（104.18.38.10 稳定，另一台偶发 TLS
    握手超时），所以按"稳定 IP -> 稳定 IP -> 备用 IP -> 正常 DNS"的顺序重试。
    """
    path = "/rest/v1/rpc/" + fn
    data = json.dumps(body).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "apikey": ANON_KEY,
        "Authorization": "Bearer " + ANON_KEY,
        "User-Agent": "MCLite-launcher/%s (+poll)" % _VER,
    }
    plan = [HOST_IP_PRIMARY, HOST_IP_PRIMARY, HOST_IP_SECONDARY, None][:max(1, attempts)]
    last = "unknown"
    for ip in plan:
        try:
            status, raw = _rpc_once(path, data, headers, timeout, ip)
            try:
                payload = json.loads(raw.decode("utf-8", "replace"))
            except Exception:
                payload = None
            if payload is not None and isinstance(payload, dict):
                if status < 500:
                    return payload
                last = "http_%d" % status
            else:
                last = "http_%d" % status
                if status < 500:
                    return {"ok": False, "error": last}
        except Exception as e:
            last = "network:%s" % e
    return {"ok": False, "error": last}


def _apply_server(payload):
    """把服务端返回写进缓存与磁盘"""
    global _state_cache
    counts = payload.get("features") or {}
    mine = payload.get("mine")
    with _lock:
        data = _normalize({
            "counts": counts,
            "mine": mine if mine is not None else (_state_cache or _default_state())["mine"],
            "updated": int(time.time()),
            "online": True,
            "error": "",
        })
        _state_cache = data
        _save(data)
    return data


def refresh(timeout=6):
    """后台线程调用：从服务端拉最新票数与我投过的项。返回 (online, error)。"""
    global _online, _last_refresh, _last_error, _state_cache
    resp = _api("poll_state", {"p_cid": client_id()}, timeout=timeout)
    if resp.get("ok"):
        _apply_server(resp)
        _online, _last_error = True, ""
    else:
        _online, _last_error = False, str(resp.get("error") or "unknown")
        # 离线时把缓存标记为 offline（保留旧票数供展示，但界面会标注）
        with _lock:
            if _state_cache is None:
                _state_cache = _load_disk()
            _state_cache["online"] = False
            _state_cache["error"] = _last_error
            _save(_state_cache)
    _last_refresh = int(time.time())
    return _online, _last_error


def refresh_async(callback=None, timeout=6):
    def run():
        ok, err = refresh(timeout)
        if callback:
            try:
                callback(ok, err)
            except Exception:
                pass
    threading.Thread(target=run, daemon=True).start()


def is_online():
    return bool(state().get("online"))


def last_error():
    return state().get("error") or ""


# ---------------------------------------------------------------- 投票

def vote(fid):
    """真实投票。返回 (成功?, 服务端当前票数或 0)。失败时界面应展示 last_error()。"""
    if fid not in FEATURES:
        return False, 0
    resp = _api("poll_vote", {"p_fid": fid, "p_cid": client_id()})
    if not resp.get("ok"):
        return False, 0
    _apply_server(resp)  # 服务端返回全量 counts，本地直接采用
    return bool(resp.get("accepted")), resp["features"].get(fid, 0)


def unvote(fid):
    if fid not in FEATURES:
        return False, 0
    resp = _api("poll_unvote", {"p_fid": fid, "p_cid": client_id()})
    if not resp.get("ok"):
        return False, 0
    _apply_server(resp)
    return bool(resp.get("accepted")), resp["features"].get(fid, 0)


def reset_mine():
    """撤回我投过的所有票（逐个调服务端，保证服务端计数一致）"""
    data = state()
    for fid in list(data["mine"]):
        unvote(fid)


def total_votes(data=None):
    data = data or state()
    return sum(data["counts"].values())


def ranking(data=None):
    data = data or state()
    return sorted(FEATURES, key=lambda f: data["counts"][f], reverse=True)
