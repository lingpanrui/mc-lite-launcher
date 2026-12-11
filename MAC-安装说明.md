# MC Lite for macOS 安装说明（免费方案）

本项目的 macOS 产物在 GitHub Actions 上用系统自带的 `codesign` 做了 **ad-hoc 临时签名**，
**没有使用 Apple 付费开发者账号，也没有公证（Notarization）**。因此它能在 Apple Silicon（M 芯片）
和 Intel  Mac 上运行，但首次打开会有一次安全提示，按下面任一方法放行即可。

## 你需要准备的产物

- `MCLite-macos-arm64.zip`：Apple Silicon（M1/M2/M3/M4）机型。
- `MCLite-macos-x64.zip`：Intel 芯片机型（含 Intel 虚拟机）。

> 不确定芯片：点左上角  →「关于本机」，看"芯片"一栏；写 Apple M 系列选 arm64，写 Intel 选 x64。

## 方法一：右键打开（最简单，推荐）

1. 双击解压 zip，得到 `MCLite-macos-*.app`。
2. **不要直接双击**。在 `.app` 上点**右键（或按住 Control 点按）→ 打开**。
3. 弹窗里再点一次「打开」。之后即可正常双击启动。

若提示"无法验证开发者"，也可到「系统设置 → 隐私与安全性」，底部会出现"仍要打开"按钮，点它。

## 方法二：终端去除隔离属性（适合提示"已损坏"时）

打开「终端」，执行（路径按实际解压位置修改）：

```bash
xattr -cr /路径/MCLite-macos-arm64.app
```

例如解压在下载目录：

```bash
xattr -cr ~/Downloads/MCLite-macos-arm64.app
```

执行后再双击 `.app` 即可。该命令只移除下载隔离标记，不修改程序本体。

## 为什么不能像正规软件那样"双击直接打开、无警告"？

macOS 的"无警告"状态需要 **Apple 公证**，而公证必须：

- 加入 Apple Developer Program（**99 美元/年**）并取得 Developer ID 证书；
- 用 `notarytool` 上传苹果服务器审核、再用 `stapler` 写入票据。

本项目按"免费、无需实名"的要求未购买该服务，所以采用 ad-hoc 签名 + 上述一次性放行。
ad-hoc 签名能满足 M 芯片"可执行文件必须签名"的强制要求，但**不能替代公证**，
也无法让别人的 Mac 完全不弹提示。

## 安全提醒

- 不要使用网上来路不明的"免费 Developer ID 证书 / P12 文件"：它们多为被盗或共享证书，
  会被苹果吊销，且可能被植入恶意代码。
- 本项目为开源软件，源码见仓库 `mclite/` 目录，可自行审计与构建。

## 未来若要彻底免提示（付费，可选）

购买 Apple Developer Program 后，可在 GitHub Actions 配置证书与 App 专用密码，
用 `codesign`（Developer ID）+ `notarytool` + `stapler` 完成签名公证，
届时用户双击即可打开，无需右键或 `xattr`。
