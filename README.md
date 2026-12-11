# MC Lite 启动器 · 正式版 v1.0

**Wind
ows + Android** 的 Minecraft 启动器：Jav
a 版与基岩版统一管理，能装模组�
��影、开联机房间。
桌面端 `MCLite-
v2.exe` 是单文件，**不需要装 Python 
/ Java / 任何运行库**就能启动
（Jav
a 版游戏本身需要的 JDK 由启动器�
�动检测并下载 Temurin）。

> 纯 Pyth
on 标准库实现，源码无第三方依赖
；Windows 端与安卓端均以 GPLv3 协议开源（安卓端基于 FCL，同为 GPLv3）。

## 下载

到 [Relea
ses](../../releases/latest) 下载：

| 文�
�� | 说明 |
| --- | --- |
| `MC-Lite-v1.0.e
xe` | Windows 桌面端，正式版 v1.0，�
�自签名 |
| `MCLite-android-1.2.0.apk` | A
ndroid 端，含 Java 版运行环境接入 |

| `MC-Lite-v1.0-src.zip` | 桌面端完整�
�码 |
| `MCLite-selfsigned.cer` / `trust-mcl
ite-cert.bat` | 自签名证书与本机信�
�脚本 |
| `SHA256SUMS.txt` | 全部资产�
� SHA-256 |

### Windows 版（三步）

1. 
把 `MC-Lite-v1.0.exe`、`MCLite-selfsigned.c
er`、`trust-mclite-cert.bat` 放在**同一�
��目录**
2. 双击 `trust-mclite-cert.bat`�
��当前用户级别，不需要管理员）�
��把发布者证书装进本机
3. 双击 `M
C-Lite-v1.0.exe` 运行，绿色免安装，�
��写注册表，数据都在 `%APPDATA%\MCLi
te`

> 不想导入证书也能跑，只是�
�次启动会提示"未知发布者"，点「
更多信息 → 仍要运行」即可。

##
# Android 版

直接安装 APK（`versionNam
e 1.2.0` / `versionCode 3` / minSdk 24）。


**注意：1.2.0 换了签名证书**（旧 
1.1.0 的 CI 私钥未保留），签名指�
�现在是
`84b0cc3a2244ea006ad73102d27d1d3c2
ab6493f12e44c2c6569b334ec55ffc7`，
所以装
过 1.1.0 的机器**必须先卸载旧版**�
��再装 1.2.0，之后版本沿用这把 key
 可直接覆盖升级。

## 桌面端 v1.2 
的功能

### 界面
- **主题系统**：�
�色 / 浅色 / 夜色蓝三套配色 + 跟�
�系统，外加绿、蓝、紫、橙四种�
�调色，
  设置里点一下就换，全�
�即时重绘，不用重启
- 全自绘组�
�（自定义按钮 / 滚动区 / 进度条 /
 下拉框 / 侧边导航），无第三方 U
I 库
- **中英双语实时切换**，语言
写入配置持久化
- 首页：已装版本
数、社区票数、我的投票、Modrinth 
入口 + 三张快速开始卡

### 版本与
启动
- **安装新版本**（版本页右�
�角按钮）：选游戏版本 + 加载器�
�带进度条与状态行；
  原版走 Moja
ng 官方源，Fabric 自动选最新 loader 
并先装好依赖的原版。
  Forge / NeoF
orge 仍需在仓库 `mclite/ui.py` 的旧界
面里安装，新版界面后续接入。
- 
**启动前自动补齐**：每次启动前�
�本地文件和官方清单对一遍，缺 j
ar、缺库、缺资源、
  natives 没解�
�都能查出来并自动补，已存在的�
�过，一般不到 1 秒
- **崩溃自动分
析**：游戏非正常退出时读 `crash-re
ports` 与 `latest.log`，
  按规则库给�
��人话结论（内存不足、Java 版本�
�对、显卡驱动、模组 Mixin 冲突、�
��前置、
  资源缺失、原生库缺失�
��登录被拒……），每条附「怎么�
��」，缺文件的还能一键补齐重试

- 扫描已安装版本（原版 / Fabric / Q
uilt / Forge / NeoForge），识别加载器�
��版本目录
- 启动时按版本自动匹�
�� Java 8/16/17/21/25，缺哪个下载哪个

- 内存分配、自定义 JVM 参数、Java
 路径、数据目录

### 内容下载（�
� PCL2 的布局）
- 左侧资源类型栏�
�模组 / 光影 / 资源包）+ 筛选卡 + 
**带真实图标的资源行**
- 数据来�
� Modrinth（官方 API 走 `mod.mcimirror.to
p` 镜像，图标仍用 CDN）
- 进详情�
�看项目页地址、每个版本的文件�
�与直链，可一键下载到对应版本�
�录
- 图标本地缓存（`%APPDATA%\MCLite
\cache\icons`）

### 功能投票
- 13 项**
真实存在的功能**（版本管理、加�
��器、启动、内存分配、整合包、�
��组、光影、
  数据包、资源包、�
��键联机、账号切换、中英切换、�
��载详情页），一功能一票，按票�
��排序

### 联机
- 游戏内「对局域�
��开放」后从 `logs/latest.log` 自动识
别端口
- 一键拉起开源隧道 [bore](h
ttps://github.com/ekzhang/bore) 的免费公�
��服务（`bore.pub`，无需注册付费）


### 账号
- 离线登录 / 外置登录（
authlib-injector）/ 微软正版（设备码
流程，需自备 Azure 公开客户端 Clie
nt ID）

### 基岩版
- 检测本机 Minecr
aft 客户端，正式版 / 预览版分别�
�动
- 服务端（BDS）：官方正式版 /
 预览版列表，按版本号取历史版�
�

## Android 端 1.2.0

`android/` 是 Kotli
n + Jetpack Compose 的配套端，定位是*
*管理 + 一键拉起**：

- **Java 版运�
��环境**：自动识别 PojavLauncher / Poj
avLauncher 中文版 / Amethyst，
  一键�
�起并可携带版本名；未安装时给�
�免费开源下载入口，装好后回来�
�动识别
- 版本清单浏览（900+ 版本
）、BDS 服务端版本、Modrinth 热门�
�置预取、燃烧式筛选
- 基岩版客�
�端检测与启动

> 说明：安卓上真�
��运行 Java 版需要 JVM + OpenGL 转译�
�（内置 ARM JRE、LWJGL 转 GL4ES），
> 
那是 PojavLauncher / Amethyst 级别的工�
��。本 App 不重造这一层，而是负�
�版本、资源、
> 联机管理，并把�
�装的运行环境一键拉起来 —— 这
样手机上也真的能玩 Java 版。

## �
��名与校验

**Windows exe** 使用自签�
��代码签名证书（`CN=MCLite Self-Signed
`，证书 SHA-1
`A382880EE6D964E45D841030330
3C373415060B3`），时间戳走 DigiCert。

文件属性里能看到签名者并检测篡
改，但根证书不在公共信任库，**�
��人电脑上仍显示"未知发布者"**，

除非导入随包 `.cer`。

**Android APK*
* 固定 release keystore 自签名（`CN=MCL
ite, OU=Launcher, O=MCLite, C=CN`），
SHA-2
56 `84b0cc3a2244ea006ad73102d27d1d3c2ab6493f1
2e44c2c6569b334ec55ffc7`。
keystore 与私�
�**不进仓库**。

下载后请核对 SHA-
256（见 Release 里的 `SHA256SUMS.txt`）�
��

```powershell
Get-FileHash .\MC-Lite-v1.0
.exe -Algorithm SHA256
Get-FileHash .\MCLite-
android-1.2.0.apk -Algorithm SHA256
```

> [!
WARNING]
> 哈希对不上说明文件被改�
��过（篡改、二次打包、下载被替�
��），**不要运行**。
> 官方构建只
从 [Releases](../../releases) 产出，不�
�过网盘、群文件、第三方站点分�
�。

## 已知限制（诚实版）

- **For
ge / NeoForge 安装还没搬进新界面**�
�新版界面的「安装新版本」支持�
�版与 Fabric；
  Forge / NeoForge 的安�
�仍在仓库 `mclite/ui.py` 那套旧界面�
��可用。
- **NeoForge** 官方 maven 在�
�分国内网络被污染，可能卡在依�
�下载。
- **基岩版客户端**由 Micros
oft Store 分发，启动器不绕过商店�
�只检测并启动已安装版本；
  可�
�安装下载的是**服务端**（BDS）。

- **微软正版登录** 需自备 Azure Clie
nt ID（免费注册但要额外几步）。

- **安卓端跑 Java 版依赖 PojavLauncher
 / Amethyst**，本 App 不自带 JVM。
- **
bore** 是共享公共隧道，延迟看线�
�，适合临时联机。

## 从源码跑

`
``powershell
启动.bat
# 需要 Python 3.10+
，仅标准库
```

打包：

```powershell

python -m pip install pyinstaller
python -m 
PyInstaller --noconfirm --clean --onefile --w
indowed `
  --name MCLite-v2 --version-file v
ersion_info_v2.txt main.py
# 产物：dist\MC
Lite-v2.exe
```

安卓端：

```powershell

cd android
# 需要 JDK 17 + Android SDK 34 +
 Gradle 8.7
gradle assembleRelease
```

## �
�码结构

```
main.py              入口�
�DPI 适配、全局异常兜底，指向 ui_
v2）
mclite/ui_v2.py      正式版界面（
自绘组件、页面路由、下载页、投
票页、设置、崩溃诊断窗）
mclite/t
heme.py      主题系统（深色/浅色/夜
色蓝 + 四强调色 + 跟随系统）
mclit
e/doctor.py     启动前文件体检、自�
�补齐、崩溃日志规则分析
mclite/i18
n.py       中英文案表与语言切换
mcl
ite/poll.py       功能投票的 13 项功�
�定义与票数
mclite/imgcache.py   模组�
��标本地缓存
mclite/modrinth.py   Modrin
th 搜索/版本/依赖（官方 + 镜像）

mclite/mojang.py     版本清单、原版安
装、inheritsFrom 合并、启动命令
mcli
te/forge.py      Forge / NeoForge 安装器�
�度
mclite/auth.py       authlib-injector �
�置登录、微软设备码登录
mclite/jav
a.py       Java 检测与 Temurin 自动下�
�
mclite/bedrock.py    基岩客户端检测�
��BDS 多版本下载与启动
mclite/tunnel.
py     局域网端口识别 + bore 隧道
mc
lite/util.py       配置、HTTP、校验、�
��压
mclite/ui.py         v1 界面（保留
：完整安装流程在这里）
android/
          FCL 底座安卓工程（GPLv3，Gradle 多模块：FCL / LWJGL / Terracotta / ZipFileSystem）

```

## 版权

**GPLv3 License**，著作权�
� `lingpanrui`（见 [LICENSE](LICENSE)）。


`MCLite-v2.exe` 版本资源（文件属性
 → 详细信息）：

| 字段 | 值 |
| -
-- | --- |
| CompanyName | MCLite 项目 |
| 
FileDescription | MC Lite 启动器 正式版
 v1.0 |
| ProductName / ProductVersion | MC L
ite / 1.0.0.0 |
| LegalCopyright | Copyright 
© 2026 lingpanrui，GPLv3 License |

## 参与
开发

见 [CONTRIBUTING.md](CONTRIBUTING.md
)。Issue / PR 都欢迎。

## 反馈与联系

- **反馈邮箱**：3878601790@qq.com。App 内「设置 → 关于 → 反馈邮箱」点一下就能发信；设备上没有邮件应用时会把地址复制到剪贴板。
- **Issue**：[提交问题](../../issues)

报错日志、机型、Android 版本、游戏版本、加载器写清楚，排查起来快很多。App 崩溃页可以直接导出日志。

## 安卓 1.12.0 架构变更（2026-12）

从 1.12.0 起安卓端换了底座：不再"管理 + 拉起 PojavLauncher / Amethyst"，而是把 Fold Craft Launcher 整仓作为工程主体，**在 App 内部直接启动 Minecraft Java 版**。

- 包名 com.mclite.android，版本 1.12.0（versionCode 10），可直接覆盖 1.11.x，同签名
- 内置 ARM 版 JRE（8 / 17 / 21 / 25）与 LWJGL → GL4ES 图形转译层，安装包约 160 MB，只含 rm64-v8a
- 首次启动必须给「所有文件访问权限」：游戏目录是 /storage/emulated/0/FCL/，不走 SAF
- 模组管理暂时用 FCL 原有能力（按 FCL 目录扫 mods），MC Lite 自己的 SAF 安装与冲突预检尚未移植
- FCL 采用 GPLv3，本 App 同样以 GPLv3 开源，保留对 Fold Craft Launcher、HMCLCore、PojavLauncher、Boat 的署名
- 完整工程源码位于本仓库 `android/` 目录（Gradle 多模块：FCL / LWJGL / Terracotta / ZipFileSystem，JDK 17 + Android SDK 34 + NDK 27）；当前发布版本 1.20.2（versionCode 13，armeabi-v7a / arm64-v8a，最低 Android 6.0）。签名 keystore、`local.properties` 与构建产物不入库

> 本文档中「Android 版 1.2.0」一节以及「安卓端跑 Java 版依赖 PojavLauncher / Amethyst」的说明只适用于 1.11.x 及更早，1.12.0 起不再成立。