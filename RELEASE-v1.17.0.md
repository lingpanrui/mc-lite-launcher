# MC Lite v1.17.0

> 本次更新把主流启动器的管理器体验补齐，并开始跨平台适配。

## 新增功能

- **实例完整 ZIP 导出 / 导入**：一键把实例的 mods、config、资源包、光影、存档等打包成单个 `.zip`，换电脑或分享直接导入；带 zip-slip 路径穿越防护。
- **实例分组筛选**：实例列表顶部新增分组下拉，快速过滤实例。
- **下载源一键测速**：设置页下载源区新增「一键测速」，并发探测官方 / BMCL 源并按吞吐排序，结果用于自动择优。
- **新手一键优化包**：实例页头部新增「⚡ 新手一键优化包」，自动创建 Fabric 实例并装齐 Sodium、Lithium、FerriteCore、EntityCulling、ImmediatelyFast、ModernFix、MemoryLeakFix、Krypton、Dynamic FPS 共 9 个优化模组。
- **整合包更新保留配置**：实例操作区新增「更新整合包（保留配置）」。更新前自动把 config / defaultconfigs / options 备份到 `backups/`；只更新整合包 index 声明的文件，已有 overrides 配置不覆盖，也不删除手动安装的模组。
- **CurseForge 可选 API Key 搜索**：内容中心 CurseForge 页可填入免费 API Key（curseforge.com/developers，邮箱注册即可、无需实名）搜索模组并跳转官网；下载仍走浏览器手动下载 + 启动器指纹校验，符合 CurseForge 分发条款。
- **跨平台适配**：macOS / Linux 下自动改用系统原生标题栏（不再强制无边框自绘窗口），GitHub Actions 新增 Ubuntu / macOS 构建任务。

## 平台说明

- Windows：单文件 `MCLite-v2.exe`，免安装。
- macOS：目前为未签名构建，首次打开请在「系统设置 → 隐私与安全性」中允许，或在访达中右键 → 打开。
- Linux：可从 GitHub Actions 产物获取单文件可执行程序（需系统 Tk 运行库）。

## 校验

- 资产：`MCLite-v2.exe`
- SHA256：见同目录 `SHA256SUMS.txt`
