# MC Lite · 安卓端

和桌面版同一个仓库的安卓版本，Kotlin + Jetpack Compose 实现，MIT 开源。

## 它是什么

安卓上要**真的运行 Java 版**，需要 ARM 架构的 JVM、LWJGL 的 OpenGL 转译和输入映射
（这正是 PojavLauncher / FCL 做的事，工程量以年计）。所以这一版把定位说清楚：

**MC Lite 安卓端 = 版本 / 内容 / 联机的配套管理端**，而不是内置 JVM 的启动器。

它能做：

- **Java 版**：读 Mojang 官方清单（900+ 版本），按正式版 / 快照筛选，看版本详情、
  复制版本 JSON 地址（可直接交给 PojavLauncher / FCL 之类工具）
- **基岩版**：检测本机是否安装，一键拉起；服务端（BDS）正式版/预览版列表，点开即下载
- **模组 / 光影 / 资源包**：Modrinth 搜索、按类型筛选；**选版本后真实下载到应用私有目录**
  （`getExternalFilesDir("downloads")`，免存储权限），带 SHA-1 校验、进度、可取消，
  完成后可通过 FileProvider 打开 / 分享
- **联机（1.9.0 增强）**：
  - 输入 `host:port` 做真实 Minecraft Server List Ping，显示版本名、协议号、在线/最大人数、
    去色码 MOTD、延迟；一键复制 / 分享地址
  - **解析桌面版 v1.9 生成的多行加入卡片**（`IP:端口`、目标版本、加载器、mods 短哈希、
    `online-mode`），也兼容单行 `IP:端口`
  - **连接前一致性校验**：本机版本 / 加载器 / mods 短哈希与卡片比对，一致 ✓ / 不一致 ✗
    并列出差异项（只提示不阻断）
  - 一键复制 / 分享完整加入说明；内置 FCL / HMCL / PCL2 / BHL 加入指引
- **PojavLauncher / FCL**：本机装了就直接拉起

## 构建

要求：JDK 17、Android SDK（compileSdk 34、build-tools 34.0.0）。仓库里没有提交 Gradle Wrapper，
CI 用 `gradle/actions/setup-gradle` 提供 Gradle 8.7，本地构建同样：

```bash
# 调试包（不注入签名时用 debug 签名）
gradle -p android assembleDebug
# 产物：android/app/build/outputs/apk/debug/app-debug.apk

# 正式包（注入固定 keystore，保证跨版本同签名、可覆盖升级）
# Windows PowerShell：
$env:MCLITE_KEYSTORE="C:\path\to\mclite-release.jks"
$env:MCLITE_KEYSTORE_PASSWORD="..."
$env:MCLITE_KEY_ALIAS="mclite"
$env:MCLITE_KEY_PASSWORD="..."
gradle -p android assembleRelease
# 产物：android/app/build/outputs/apk/release/app-release.apk
```

> 签名材料（`.signing/`、`android/*.jks`、`android/local.properties`）均在 `.gitignore` 中，
> **绝不提交**；CI 侧通过 GitHub Actions Secrets（`KEYSTORE_BASE64` / `KEYSTORE_PASSWORD` /
> `KEY_ALIAS` / `KEY_PASSWORD`）注入。覆盖升级要求新旧 APK 使用同一证书指纹。

### 签名现状（android-1.9.0，务必知悉）

- 1.9.0 release 由 `.signing/mclite-release.jks`（alias `mclite`）签名，证书 SHA-256：
  `c03b83acde011eb8fe85bf77bf6936a4d074b0aaf2d0c9a3c50b918fea55c6eb`。
- 它与历史归档 `MCLite-android-1.2.0.apk` 的证书 SHA-256
  `84b0cc3a2244ea006ad73102d27d1d3c2ab6493f12e44c2c6569b334ec55ffc7` **不同**
  （旧 `android/MCLite-android.jks` 的口令未纳入仓库，无法用其复签）。
- 因此：**已安装归档版 1.2.0 的设备需先卸载一次，再安装 1.9.0**（测试模拟器已验证卸载后可正常安装）；
  自 1.9.0 起的后续 1.9.x 版本沿用同一把 `mclite-release.jks`，可直接覆盖升级。

## 结构

```
android/
├─ settings.gradle.kts
├─ build.gradle.kts
└─ app/
   ├─ build.gradle.kts           # AGP 8.5 / Kotlin 1.9 / Compose BOM 2024.06
   └─ src/main/
      ├─ AndroidManifest.xml     # INTERNET 权限 + FileProvider
      ├─ res/xml/file_paths.xml  # FileProvider 共享路径
      └─ java/com/mclite/android/
         ├─ MainActivity.kt      # Compose 界面：首页 / Java / 基岩 / 模组 / 联机
         └─ Api.kt               # Mojang、Modrinth（含真实下载+SHA-1）、BDS、SLP、卡片解析
```

## 说明

- 网络库只用系统自带的 `HttpURLConnection` + `org.json`，不引 OkHttp/Retrofit，
  减小体积也少踩版本坑。
- Server List Ping 是手写的 VarInt + 握手包，任何 Java 版服务端都适用。
- 下载文件落在应用私有外部目录，无需 `WRITE_EXTERNAL_STORAGE`；通过 FileProvider 授权打开/分享。
- 基岩版通过 `com.mojang.minecraftpe` 的启动 Intent 拉起，没有安装则跳下载页。
- 应用不包含任何账号密码存储；联机地址只在本机内存里。
