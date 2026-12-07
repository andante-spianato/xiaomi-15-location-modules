# 小米 15 融合定位与网络定位模块

在小米 15（`dada`）的 xiaomi.eu 系统上恢复国行定位组件。两个 Magisk 模块可以独立构建和安装。适配固件为 Android 16、`OS3.0.307.0.WOCCNXM`。安装器会校验设备代号、ROM 版本和原厂 APK 的 SHA-256。

| 模块 | 系统定位接口 | 用途 |
| --- | --- | --- |
| 融合定位 v2 | `fused` | 挂载国行融合 APK、5 个 arm64 库和静态资源覆盖包。重启后首次解锁时，系统自动选择小米融合服务。Google 融合组件可以保持启用。 |
| 网络定位 v1 | `network` | 挂载国行 Metok APK 和 4 个 arm64 库，供系统选择。实际绑定取决于当前 ROM 和已有组件状态。 |

融合模块仅覆盖 Android 的两个资源：`config_enableFusedLocationOverlay=false` 和 `config_fusedLocationProviderPackageName=com.xiaomi.location.fused`。它作用于系统融合接口，Google Play 自身的位置 API 仍可单独使用。两模块均不修改卫星定位驱动。

## Windows 一键打包

从 [v0.3.0 下载 Windows x64 工具](https://github.com/andante-spianato/xiaomi-15-location-modules/releases/download/v0.3.0/DadaLocationKit-win-x64.zip)，解压后双击 `DadaLocationKit-win-x64.exe`。首次安装直接点 **从小米官方下载所需数据（5.36 MiB）**，选一个输出目录。工具内置本项目已签名的融合选择规则。生成的两个 ZIP 可以在 Magisk 中分别安装。

| 手头已有 | 选哪个入口 | 准备什么 |
| --- | --- | --- |
| 首次装 xiaomi.eu，手头没有原厂文件 | 从小米官方下载所需数据 | 工具向小米官方 CDN 发送两个 HTTP Range 请求，在线还原并校验两个 APK。 |
| 同版本国行手机，或装有两款原厂组件的同版手机 | 从已连接的手机读取 | 电脑装好 ADB 并在手机上授权 USB 调试。只读传输两个 APK，约 6 MiB。 |
| 两份原厂 APK，或本项目旧版的融合、网络模块 ZIP | 选择目录 | 把两份文件放在同一目录；旧模块 ZIP 保留原文件名。支持 APK 和旧模块混合输入。 |
| 只有对应版本的国行线刷包 | 选择线刷包 | 直接选择 `.tgz`、`.tar` 或已解出的 `super.img`。输出盘为临时 product 分区预留 4 GiB 可用空间。 |

在线模式仅适配上文指定的版本。成功一次的 OTA 响应体共 5,618,948 字节，原包为 8,474,789,452 字节。两个独立的 CDN 可供重试。工具拒绝整包响应，并核验 OTA 数据块和最终 APK 的 SHA-256。[索引来源与校验过程](docs/official-ota.md)

工具校验原厂 APK 的 SHA-256。本地线刷包模式还校验 product 分区，Windows 首次使用此模式时从 [erofs-tools 上游](https://github.com/sekaiacg/erofs-tools/releases/tag/v1.9.4-261112) 下载约 4.4 MB，校验固定 SHA-256 后缓存。手机和 APK/旧模块目录模式可以离线使用。

命令行用户可用 `DadaLocationKit-win-x64.exe --official --out out`，或把 `--official` 换成 `--adb`、线刷包或目录的路径。多设备可加 `--serial 设备号`。在有 Python 3.9+ 的电脑上，也可下载本项目源码和同一 Release 的 `DadaFusedPolicy.apk`，用 `python quick.py --official --policy DadaFusedPolicy.apk --out out`。Linux/macOS 仅本地线刷包模式需要本机提供支持 `--cat` 的 `dump.erofs`。以下各节保留手动提取和从源码编译的方式。

<details>
<summary>从源码构建 Windows 打包工具</summary>

发布版本使用 Windows x64、CPython 3.14.5（含 Tcl/Tk）和 PyInstaller 6.22.3。在干净的 Python 虚拟环境安装该版本 PyInstaller。将 Release 中的 `DadaFusedPolicy.apk` 放在源码根目录，运行：

```powershell
python -m PyInstaller --onefile --name DadaLocationKit-win-x64 --add-data "DadaFusedPolicy.apk:." --add-data "network/action.sh:network" --add-data "official-ota.json:." quick.py
```

产物在 `dist/`。快速打包入口固定校验规则 APK 的哈希；需要更换签名或规则的开发者可用下文的 `build.py fused` 完全从源码构建模块。

</details>

## 准备原厂文件

从匹配版本的国行 fastboot 固件提取 product 分区。例如，在 Linux 上解开 fastboot 固件后，用 `simg2img` 将稀疏 `images/super.img` 转为原始 super 镜像，再用 `lpunpack` 解出 `product_a.img`。以只读方式挂载其 EROFS 文件系统后，取下表中的 APK。也可以直接使用已经提取且哈希匹配的 APK。

| 模块 | 相对于 product 分区根的路径 | SHA-256 |
| --- | --- | --- |
| 融合 | `app/FusedLocationProvider/FusedLocationProvider.apk` | `67e8b929b1284aa8c0c57ff07e4ae15010f1ec961f57f71bd76501a814df6912` |
| 网络 | `priv-app/MetokNLP/MetokNLP.apk` | `846c84ea6468d3e3e6e71496ec3ac0fb91760ced00427e7c062e5da01384e8d3` |

将所需的 APK 放入本地 `inputs` 目录。构建器从同一个已校验 APK 提取 JNI 库。发行源码仅包含本项目的适配代码；原厂组件由使用者自行提供，其权利归各自权利人。

Linux 示例（从仓库根目录运行）。先设置 `SUPER_IMG` 指向已解包固件中的稀疏 super.img。临时目录需要能容纳解开的分区。

```sh
(
  set -eu
  work=$(mktemp -d)
  mkdir -p inputs "$work/parts" "$work/product"
  simg2img "${SUPER_IMG:?set SUPER_IMG first}" "$work/super.raw"
  lpunpack -p product_a "$work/super.raw" "$work/parts"
  sudo mount -t erofs -o ro,loop,nosuid,nodev,noexec "$work/parts/product_a.img" "$work/product"
  trap 'sudo umount "$work/product"' EXIT
  cp "$work/product/app/FusedLocationProvider/FusedLocationProvider.apk" inputs/
  cp "$work/product/priv-app/MetokNLP/MetokNLP.apk" inputs/
  sha256sum inputs/*.apk
  echo "Extracted partition images are in $work"
)
```

## 构建

需要 Python 3.9 或更高版本。网络模块用 Python 标准库即可构建。融合覆盖包和可选探针还需要 JDK 17、Android SDK Build Tools 和 Android 35 平台的 `android.jar`。在仓库根目录运行。以下是 PowerShell 示例，按本机 SDK 选择已安装的构建工具版本。

```powershell
python build.py network --apk inputs/MetokNLP.apk

$bt = Join-Path $env:ANDROID_HOME 'build-tools/35.0.0'
$platform = Join-Path $env:ANDROID_HOME 'platforms/android-35/android.jar'
$key = Join-Path $env:USERPROFILE 'dada-location.p12'
# 首次创建自己的签名文件，按提示输入密码，并保存它以便构建更新。
& "$env:JAVA_HOME/bin/keytool" -genkeypair -keystore $key -alias location -keyalg RSA -keysize 2048 -validity 3650 -dname "CN=Dada Location"
$sign = @('--build-tools', $bt, '--android-jar', $platform, '--jdk', $env:JAVA_HOME, '--keystore', $key, '--alias', 'location')
python build.py fused --apk inputs/FusedLocationProvider.apk @sign
python build.py probe @sign
```

签名工具默认交互读取密码。自动构建时可从密钥管理器设置环境变量 `LOCATION_KS_PASS`。输出位于 `out/`，文件包括所选模块 ZIP 或 `Probe.apk`。各使用者的签名不同，生成的覆盖 APK 和模块 ZIP 的整体哈希随之不同。

## 安装和验收

在 Magisk 应用中从本地安装所需 ZIP，重启后首次解锁。模块布局面向 Magisk 应用和 `magisk --install-module`。两个模块分别使用 `dada_stock_fused_location` 与 `dada_stock_network_location` 作为 ID，同一 ID 的安装会升级已有模块。

先运行以下只读命令查看实际生效值和绑定，再运行探针。

```sh
adb shell cmd overlay lookup --verbose android android:bool/config_enableFusedLocationOverlay
adb shell cmd overlay lookup --verbose android android:string/config_fusedLocationProviderPackageName
adb shell dumpsys location
```

融合模块生效时，前两项分别显示 `false` 和 `com.xiaomi.location.fused`。在 `fused provider` 下检查小米服务的 `target service` 以及 `connected=true`。网络模块可在 `network provider` 下核对 `com.xiaomi.metoknlp` 和连接状态。首次解锁前，融合服务可能暂时未绑定。

探针向系统融合接口申请 55 秒平衡功耗定位，每秒一次，日志包含位置时间戳是否晚于测试开始、回调时间和系统报告的精度。探针不记录经纬度。

```sh
adb install out/Probe.apk
adb shell pm grant local.dada.fusedcheck android.permission.ACCESS_COARSE_LOCATION
adb shell pm grant local.dada.fusedcheck android.permission.ACCESS_FINE_LOCATION
adb shell am start -n local.dada.fusedcheck/.Probe --es trial manual
# 约 55 秒后查看本轮 BEGIN 至 END 的记录，测试结束后卸载。
adb logcat -d -s DadaFusionCheck:I
adb uninstall local.dada.fusedcheck
```

部分系统限制 ADB 授权，请先确认探针已有前台定位权限。检查 Google 和 Metok 的组件状态时以本机数据为准。

## 真机记录与回退

- 已验证组合为小米 15、上述 ROM 和 Magisk 31.1。融合 v2 的原始本地构建经一次重启，首次解锁后、安装探针前，系统已连接小米融合服务。Google 融合组件仍启用。
- 首轮 55 秒收到 0 次回调，系统在约 52 毫秒后将提供方请求改为 OFF。重新分开安装、授权与启动，复测 55 秒收到 55 次新位置，旧位置 0 次。上述数据反映回调节奏，坐标准确度需要单独测量。
- 网络定位实测时，Google 的网络定位组件此前已被单独禁用，系统连接 Metok。网络模块安装脚本只部署文件。其 Magisk「操作」按钮会恢复 Google 网络定位组件的默认状态，并在系统确认绑定 Google 后标记网络模块为下次重启停用。融合 v2 无操作按钮。
- 撤回融合改动可在 Magisk 停用融合模块并重启。若已有旧版融合模块，保留其 ZIP 可用于回到旧版。若曾手动禁用 Google 网络定位组件，请在移除网络模块前核对网络提供方和相应的组件状态。

本项目为独立适配。原创脚本、资源和探针使用 [MIT 许可证](LICENSE)。[Magisk 模块格式](https://topjohnwu.github.io/Magisk/guides.html) · [Android 运行时资源覆盖](https://source.android.com/docs/core/runtime/rros)
