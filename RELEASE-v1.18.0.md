# MC Lite v1.18.0

> 本次主打「异地一键邀请码联机」，并补齐 Intel Mac 构建。

## 新增功能

- **★ EasyTier 一键邀请码联机（Windows）**：联机页新增推荐卡片。房主点「🏠 一键开房」自动下载/启动 EasyTier 节点并生成邀请码；好友粘贴邀请码点「🚪 加入房间」即可打通虚拟局域网，加入后可一键写入 `servers.dat`。免费、无需实名，与安卓 FCL 内置的 EasyTier 同源。
  - 首次运行需允许管理员权限（创建虚拟网卡），卡片内提供「管理员重启」按钮。
  - 内置多个公共共享节点，支持自动发现与 P2P 组网。
  - 说明：当前 Windows 玩家之间互通；与安卓 Terracotta 的 `U/XXXX` 私有邀请码格式暂不保证直接互通（协调协议不同），后续可对齐。
- **Intel Mac（x64）CI 构建**：GitHub Actions 现在同时产出 Apple Silicon（arm64）与 Intel（x64）两个 macOS 包，覆盖 Intel 虚拟机/老 Mac。

## 联机能力总览（Windows）

- 同 WiFi/局域网：检测游戏「对局域网开放」端口与内网 IP，一键写入 servers.dat。
- 异地：EasyTier 邀请码一键组网（新，推荐）；另有 ZeroTier/Tailscale/Radmin 图文教程与 bore 公网隧道。
- 集成服务端：自动下载官方 server.jar、接受 EULA、启停与端口检测。
- 加入卡片：版本/加载器/模组短哈希一致性校验，防止模组不一致崩服。

## 平台说明

- Windows：单文件 `MCLite-v2.exe`，免安装。
- macOS：arm64 与 x64 均为未签名构建，首次打开请在「系统设置 → 隐私与安全性」允许，或访达右键 → 打开。
- Linux：GitHub Actions 产出 `MCLite-linux-x64`，或在 WSL/Ubuntu 直接 `python3 main.py`（需 `python3-tk`）。

## 校验

- 资产：`MCLite-v2.exe`
- SHA256：见同目录 `SHA256SUMS.txt`
