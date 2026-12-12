# -*- coding: utf-8 -*-
"""EasyTier 一键邀请码异地组网（Windows 端，v1.18.0）

与安卓 FCL 内置的 Terracotta/EasyTier 同源（EasyTier 2.x），Windows 玩家之间
通过相同的「网络名 + 网络密钥」经公共共享节点自动发现并 P2P 组网，无需公网 IP、
无需端口映射、无需实名。

设计要点：
- 组件按需下载到 ``%APPDATA%/MCLite/tools/easytier``（约 32MB，含 wintun.dll）；
- 邀请码 = ``MCLITE-ET1:<base64url(json)>``，内含网络名/密钥/房主虚拟 IP；
- 房主固定虚拟 IP 10.126.126.1，加入者用 DHCP 自动获取同网段地址；
- core 以子进程常驻，stdout 逐行回调；``easytier-cli node -o json`` 查自身 IP；
- Windows 创建 TUN 虚拟网卡需要管理员权限，权限错误由 UI 提示提权重启。

注意：本模块只负责 Windows 端标准 EasyTier 网络；与安卓 Terracotta 的
``U/XXXX`` 私有邀请码格式不保证直接互通（其协调服务器/凭证格式不同）。
"""
import base64
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time

from . import util

ET_VERSION = "v2.6.4"
ET_API = "https://api.github.com/repos/EasyTier/EasyTier/releases/tags/%s" % ET_VERSION
# 公共共享节点（社区/官方）。启动时依次尝试，用户也可在设置里覆盖。
DEFAULT_PEERS = [
    "tcp://public.easytier.top:11010",
    "tcp://public.easytier.cn:11010",
    "tcp://easytier.public.kkrainbow.top:11010",
]
HOST_VIRTUAL_IP = "10.126.126.1"
HOST_SUBNET = "10.126.126.0/24"
INVITE_PREFIX = "MCLITE-ET1:"

# 日志里的权限/TUN 错误特征
_PERM_PATTERNS = [
    "permission denied", "access is denied", "administrator", "elevation",
    "wintun", "failed to create tun", "create tun device", "open tun",
    "特权", "管理员", "拒绝访问",
]


def easytier_dir():
    return os.path.join(util.app_root(), "tools", "easytier")


def _find_exe(name):
    """在组件目录里递归找 easytier-core.exe / easytier-cli.exe。"""
    root = easytier_dir()
    direct = os.path.join(root, name)
    if os.path.isfile(direct):
        return direct
    for dirpath, _dirs, files in os.walk(root):
        if name in files:
            return os.path.join(dirpath, name)
    return None


def core_path():
    return _find_exe("easytier-core.exe")


def cli_path():
    return _find_exe("easytier-cli.exe")


def ensure_easytier(status=None, progress=None):
    """确保 easytier-core.exe 存在，缺失则下载解压（约 32MB）。返回 core 路径。"""
    status = status or (lambda s: None)
    progress = progress or (lambda f: None)
    exe = core_path()
    if exe and os.path.isfile(exe):
        return exe
    if not sys.platform.startswith("win"):
        raise RuntimeError("EasyTier 一键组网目前仅支持 Windows")
    status("下载 EasyTier 组网组件（约 32MB）")
    release = util.http_json(ET_API)
    asset = None
    for item in release.get("assets") or []:
        if item.get("name") == "easytier-windows-x86_64-%s.zip" % ET_VERSION:
            asset = item
            break
    if not asset:
        # 退而求其次：任意 windows-x86_64 zip
        for item in release.get("assets") or []:
            if "windows-x86_64" in (item.get("name") or "") and item["name"].endswith(".zip"):
                asset = item
                break
    if not asset:
        raise IOError("没有找到 EasyTier Windows x64 发布包")
    target_dir = easytier_dir()
    os.makedirs(target_dir, exist_ok=True)
    archive = os.path.join(target_dir, "easytier.zip")
    util.download_file(asset["browser_download_url"], archive,
                      on_bytes=lambda got, total: progress(min(0.95, got / total) if total else 0.4),
                      desc="EasyTier 组件")
    util.safe_extract_zip(archive, target_dir, skip_prefix=())
    exe = core_path()
    if not exe:
        raise IOError("EasyTier 解压失败：找不到 easytier-core.exe")
    progress(1.0)
    status("EasyTier 组件已就绪")
    return exe


# ---------------------------------------------------------------- 邀请码
def encode_invite(network_name, network_secret, host_ip="", host_port=25565):
    payload = {
        "v": 1,
        "n": network_name,
        "s": network_secret,
        "ip": host_ip or HOST_VIRTUAL_IP,
        "port": int(host_port or 25565),
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return INVITE_PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_invite(code):
    """解析邀请码，返回 {n,s,ip,port}；非法时抛 ValueError。"""
    code = (code or "").strip()
    if not code:
        raise ValueError("邀请码为空")
    if code.startswith(INVITE_PREFIX):
        b64 = code[len(INVITE_PREFIX):]
        pad = "=" * (-len(b64) % 4)
        try:
            raw = base64.urlsafe_b64decode(b64 + pad)
            data = json.loads(raw.decode("utf-8"))
        except Exception as e:
            raise ValueError("邀请码格式错误：%s" % e)
        n = str(data.get("n") or "").strip()
        s = str(data.get("s") or "").strip()
        if not n or not s:
            raise ValueError("邀请码缺少网络名/密钥")
        return {
            "n": n,
            "s": s,
            "ip": str(data.get("ip") or HOST_VIRTUAL_IP).strip(),
            "port": int(data.get("port") or 25565),
        }
    # 兼容直接粘贴 name:secret
    if ":" in code and " " not in code:
        n, s = code.split(":", 1)
        if n.strip() and s.strip():
            return {"n": n.strip(), "s": s.strip(), "ip": HOST_VIRTUAL_IP, "port": 25565}
    raise ValueError("无法识别的邀请码（应以 %s 开头）" % INVITE_PREFIX)


def new_network_identity():
    return "mclite-%s" % secrets.token_hex(4), secrets.token_urlsafe(12)


# ---------------------------------------------------------------- 进程管理
def _base_args(core_exe, network_name, network_secret, peers, extra):
    args = [core_exe,
            "--network-name", network_name,
            "--network-secret", network_secret]
    peer_list = list(peers or DEFAULT_PEERS)
    # EasyTier v2.6.4：-e/--external-node 仅允许出现一次（公共发现节点）；
    # 多个初始对等节点必须用 -p/--peers（多值），否则 clap 以退出码 2 拒绝。
    if peer_list:
        args += ["-p"] + peer_list
    args += extra
    return args


def _spawn(args, on_line):
    import collections
    flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", creationflags=flags,
        cwd=os.path.dirname(args[0]),
    )
    logs = collections.deque(maxlen=80)
    proc.et_logs = logs

    def reader():
        try:
            for line in proc.stdout:
                line = line.rstrip()
                if line:
                    logs.append(line)
                    if on_line:
                        on_line(line)
        except Exception:
            pass

    threading.Thread(target=reader, daemon=True).start()
    return proc


def _tail_logs(proc, n=14):
    try:
        return "\n".join(list(getattr(proc, "et_logs", []))[-n:])
    except Exception:
        return ""


def start_host(host_port=25565, peers=None, on_line=None, on_ready=None, on_error=None):
    """房主：固定虚拟 IP 10.126.126.1，启动 core 并等待自身 IP 就绪。

    返回 dict：{proc, name, secret, invite, host_ip, port}。
    """
    core_exe = ensure_easytier(status=lambda s: on_line(s) if on_line else None)
    name, secret = new_network_identity()
    args = _base_args(core_exe, name, secret, peers, [
        "-i", HOST_VIRTUAL_IP,
        "-l", "tcp://0.0.0.0:11010",
        "--hostname", "mclite-host",
    ])
    proc = _spawn(args, on_line)
    info = {"proc": proc, "name": name, "secret": secret,
            "host_ip": HOST_VIRTUAL_IP, "port": int(host_port)}

    def watch():
        ip = None
        deadline = time.time() + 25
        while time.time() < deadline:
            if proc.poll() is not None:
                if on_error:
                    tail = _tail_logs(proc)
                    detail = ("\n\n最近输出：\n" + tail) if tail else ""
                    on_error("EasyTier 进程已退出（退出码 %s），常见原因：未以管理员运行、虚拟网卡创建失败、公共节点不可达或参数错误。%s"
                             % (proc.returncode, detail))
                return
            ip = query_self_ip()
            if ip:
                break
            time.sleep(1.5)
        invite = encode_invite(name, secret, ip or HOST_VIRTUAL_IP, host_port)
        info["invite"] = invite
        info["host_ip"] = ip or HOST_VIRTUAL_IP
        if on_ready:
            on_ready(info)

    threading.Thread(target=watch, daemon=True).start()
    return info


def start_join(invite_code, peers=None, on_line=None, on_ready=None, on_error=None):
    """加入者：解析邀请码，DHCP 自动获取虚拟 IP，启动 core。返回 dict。"""
    core_exe = ensure_easytier(status=lambda s: on_line(s) if on_line else None)
    data = decode_invite(invite_code)
    args = _base_args(core_exe, data["n"], data["s"], peers, [
        "-d", "true",
        "--no-listener",
        "--hostname", "mclite-join",
    ])
    proc = _spawn(args, on_line)
    info = {"proc": proc, "name": data["n"], "secret": data["s"],
            "host_ip": data["ip"], "port": data["port"], "invite": invite_code}

    def watch():
        deadline = time.time() + 25
        while time.time() < deadline:
            if proc.poll() is not None:
                if on_error:
                    tail = _tail_logs(proc)
                    detail = ("\n\n最近输出：\n" + tail) if tail else ""
                    on_error("EasyTier 进程已退出（退出码 %s），请检查邀请码、网络、管理员权限或参数。%s"
                             % (proc.returncode, detail))
                return
            if query_self_ip():
                break
            time.sleep(1.5)
        if on_ready:
            on_ready(info)

    threading.Thread(target=watch, daemon=True).start()
    return info


def query_self_ip(timeout=6):
    """用 easytier-cli node -o json 查本机虚拟 IPv4；失败返回 None。"""
    cli = cli_path()
    if not cli:
        return None
    try:
        flags = 0x08000000 if sys.platform.startswith("win") else 0
        out = subprocess.run([cli, "node", "-o", "json"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, creationflags=flags)
        text = (out.stdout or "") + (out.stderr or "")
        m = re.search(r'"ipv4"\s*:\s*"([0-9.]+)"', text)
        if m:
            return m.group(1)
        m = re.search(r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b", text)
        return m.group(1) if m else None
    except Exception:
        return None


def detect_permission_error(line):
    low = (line or "").lower()
    return any(p in low for p in _PERM_PATTERNS)


def stop_core(proc):
    if not proc:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def admin_restart():
    """以管理员身份重启当前启动器（Windows），用于创建虚拟网卡。"""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        # 打包后 sys.executable 即 exe 本身，参数只取 argv[1:]；
        # 源码运行时 sys.executable 是 python.exe，需把脚本路径 argv[0] 一并传入。
        if getattr(sys, "frozen", False):
            args = sys.argv[1:]
        else:
            args = sys.argv
        params = " ".join('"%s"' % a for a in args)
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable, params, None, 1)
        return rc > 32
    except Exception:
        return False
