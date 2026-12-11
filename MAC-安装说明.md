# MC Lite for macOS 安装说明（免费方案）

本项目的 macOS 产物在 GitHub Actions 上用系统自带的 `codesign` 做了 **ad-hoc 临时签名**，
**没有使用 Apple 付费开发者账号，也没有公证（Notarization）**。因此它能在 Apple Silicon（M 芯片）
和 Intel Mac 上运行，但首次打开会有一次安全提示，按下面任一方法放行即可。

> 这是免费开源软件的常见分发方式：LosslessCut、CopyQ、PeaZip、Boring Notch 等热门开源项目的
> GitHub 免费版同样未公证，首次也需要右键打开或执行一次 `xattr`。这不是软件损坏，也不代表有病毒。

## 一、先选对芯片版本

- `MCLite-macos-arm64.zip`：Apple Silicon（M1/M2/M3/M4）机型。
- `MCLite-macos-x64.zip`：Intel 芯片机型（含 Intel 虚拟机）。

> 不确定芯片：点左上角  →「关于本机」，看"芯片"一栏；写 Apple M 系列选 **arm64**，写 Intel 选 **x64**。
> Intel 版在 M 芯片上也能靠 Rosetta 2 运行，但优先选原生 arm64 版。

## 二、方法一：右键打开（最简单，推荐先试）

1. 双击解压 zip，得到 `MCLite-macos-*.app`，把它拖到「应用程序」文件夹（可选但推荐）。
2. **不要直接双击**。在 `.app` 上点**右键（或按住 Control 点按）→ 打开**。
3. 弹窗里再点一次「打开」。之后即可正常双击启动。

### 不同 macOS 版本的差异

- **macOS 13 Ventura 及更早**：右键菜单里直接有「打开」，点两次即可。
- **macOS 14 Sonoma / 15 Sequoia / 26 Tahoe**：苹果逐步收紧，右键「打开」可能不再出现，
  或提示"无法验证开发者"。此时改用下面两种方式之一：
  - 打开一次（哪怕被拦），然后进入 **系统设置 → 隐私与安全性**，拉到最底部，
    会出现「仍要打开」按钮，点击并输入开机密码；
  - 或直接用**方法二**的终端命令，最省事。

## 三、方法二：终端去除隔离属性（提示"已损坏/无法验证"时首选）

打开「启动台 → 其他 → 终端」，执行下面命令（把路径换成你实际解压的位置）：

```bash
xattr -cr ~/Downloads/MCLite-macos-arm64.app
```

Intel 版把文件名换成 `MCLite-macos-x64.app`：

```bash
xattr -cr ~/Downloads/MCLite-macos-x64.app
```

**路径含空格或不确定时**：输入 `xattr -cr `（末尾留一个空格），然后用鼠标把 `.app`
从访达**拖进终端窗口**，路径会自动填好，回车执行即可。执行后再双击 `.app` 就能打开。

该命令只移除 Safari/浏览器下载时打上的 `com.apple.quarantine` 隔离标记，**不修改程序本体**。
若提示 `No such file`，说明路径不对，用上面的"拖入终端"方式重新生成路径。

> 若 `.app` 已放进「应用程序」，路径改为 `/Applications/MCLite-macos-arm64.app`。

## 四、常见报错对照

| 弹窗提示 | 原因 | 处理 |
|---|---|---|
| "无法打开，因为无法验证开发者" | 未公证，Gatekeeper 拦截 | 方法一右键打开，或方法二 `xattr -cr` |
| "已损坏，应移到废纸篓" | 下载隔离标记 + 未公证（并非真损坏） | 方法二 `xattr -cr` 后重试 |
| "无法打开，因为来自身份不明的开发者" | 同上 | 右键 → 打开，或 `xattr -cr` |
| M 芯片上直接闪退 / `killed: 9` | 可执行文件缺少签名 | 本项目 CI 已做 ad-hoc 签名；若仍出现，重新下载最新 zip 并 `xattr -cr` |
| 提示需要安装 Rosetta 2（仅 Intel 版在 M 芯片上） | 运行 x64 程序的转译层 | 按弹窗提示安装 Rosetta 2（苹果官方免费），或改用 arm64 版 |

## 五、为什么不能像正规软件那样"双击直接打开、无警告"？

macOS 的"无警告"状态需要 **Apple 公证（Notarization）**，而公证必须：

- 加入 Apple Developer Program（**99 美元/年**）并取得 Developer ID 证书；
- 用 `notarytool` 上传苹果服务器审核、再用 `stapler` 写入票据。

本项目按"免费、无需实名"的要求未购买该服务，所以采用 ad-hoc 签名 + 上述一次性放行。
ad-hoc 签名能满足 M 芯片"可执行文件必须签名"的强制要求，但**不能替代公证**，
也无法让别人的 Mac 完全不弹提示。

## 六、安全提醒

- 不要使用网上来路不明的"免费 Developer ID 证书 / P12 文件"：它们多为被盗或共享证书，
  会被苹果吊销，且可能被植入恶意代码。
- 只从本项目官方 GitHub Releases 下载；开源代码见仓库 `mclite/` 目录，可自行审计与构建。
- 不要为了图省事全局关闭 Gatekeeper（`spctl --master-disable`），那会降低整台 Mac 的安全性；
  针对单个 App 用上面的 `xattr` 或右键放行即可。

## 七、未来若要彻底免提示（付费，可选）

购买 Apple Developer Program 后，可在 GitHub Actions 配置证书与 App 专用密码，
用 `codesign`（Developer ID）+ `notarytool` + `stapler` 完成签名公证，
届时用户双击即可打开，无需右键或 `xattr`。这也是 LosslessCut 等项目"免费 GitHub 版 +
付费商店签名版"的常见做法。
