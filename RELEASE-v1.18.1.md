# MC Lite v1.18.1

> 修复 v1.18.0 一键开房必失败的问题。

## 修复

- **EasyTier 开房退出码 2（关键）**：EasyTier v2.6.4 的 `-e/--external-node` 只允许出现一次，
  旧版把多个公共节点循环拼成多个 `-e`，被 clap 直接拒绝（`cannot be used multiple times`）。
  现改为多个初始节点统一用 `-p/--peers`（多值）传入，房主/加入者参数均已在本机用真实
  `easytier-core 2.6.4` 验证可正常启动。
- **失败诊断增强**：EasyTier 进程异常退出时，弹窗与状态会附带最近的真实输出（权限、节点、
  参数等），不再只显示笼统的通用提示。
- **管理员重启参数修正**：打包成单文件 exe 后，提权重启不再把 exe 自身路径重复作为参数传入。

## 联机使用要点（Windows）

- 一键开房/加入需要**管理员权限**创建虚拟网卡：右键启动器 → 以管理员身份运行，
  或在联机卡片点「管理员重启」。
- 房主点「🏠 一键开房」生成 `MCLITE-ET1:` 邀请码；好友粘贴后点「🚪 加入房间」，
  成功后可一键写入 `servers.dat`。
- 当前保证 Windows 玩家之间互通；与安卓 FCL 的 Terracotta 邀请码格式暂不互通。

## 平台

- Windows：`MCLite-v2.exe` 单文件免安装。
- macOS：arm64 / x64 双架构 CI 产物，ad-hoc 签名、未公证，首次按 `MAC-安装说明.md` 放行。
- Linux：GitHub Actions 产物或 WSL/Ubuntu 直接 `python3 main.py`。

## 校验

- 资产：`MCLite-v2.exe`
- SHA256：见同目录 `SHA256SUMS.txt`
