# 国行 OTA 在线提取

此索引绑定小米 15（dada）的 OS3.0.307.0.WOCCNXM 全量 OTA，文件名为 `dada-ota_full-OS3.0.307.0.WOCCNXM-user-16.0-135abb5f28.zip`。程序在本机从小米的 `cdnorg.d.miui.com` 或 `bn.d.miui.com` 获取数据。Git 仓库保存范围、长度和摘要，Release 提供打包工具与独立编译的规则 APK。

## 如何核对索引

1. 读官方 ZIP 的 ZIP64 中央目录。`payload.bin` 使用 STORE，数据从文件偏移 4830 开始。解析 CrAU v2 文件头，读取 310071 字节的 manifest，其 SHA-256 为 `338c3dae6ef5fe961311587707003ff897ac7b00c79094b87e1fc42fde5613e5`。manifest 后有 267 字节签名区，然后是数据区。坐标以 ZIP 起点为零。
2. 按 Android [update_metadata.proto](https://android.googlesource.com/platform/system/update_engine/+/refs/heads/main/update_metadata.proto) 查找 product 的 `new_partition_info`。其长度及 SHA-256 和本仓库 `firmware.py` 校验的线刷包 product 分区相同，因此可以用同版线刷包离线计算文件布局。
3. 在完整 product 镜像上执行 `dump.erofs -e --path=/app/FusedLocationProvider/FusedLocationProvider.apk product.img`，以及 `--path=/priv-app/MetokNLP/MetokNLP.apk`。两文件的物理簇分别从 112865280、3657674752 起，每簇 4096 字节且在各文件内连续，共 658 和 298 簇。逐簇与已知哈希的原厂 APK 比较，索引中的 0 表示可直接复制的完整原始簇，正整数为 LZ4 解压后的逻辑长度。
4. 将物理簇区间与 manifest 的 product 安装操作目标 extents 求交，选中四个 REPLACE_XZ 操作，每个解压为 2 MiB。把操作的压缩长度、data_sha256_hash 和 ZIP 绝对偏移记录在 `official-ota.json`。相邻三段可合并请求。

| 官方 ZIP 中的闭区间 | 响应体大小 |
| --- | ---: |
| 3264106757–3268064508 | 3,957,752 B |
| 6147264265–6148925460 | 1,661,196 B |

工具要求 HTTP 206、准确的 Content-Range、预期的文件总长及响应体大小。HTTP 200 或重定向时关闭响应，切换另一个官方源。数据块、解压长度和最终两份 APK 都通过校验后，才打包 Magisk 模块。正常成功联网量为 5.36 MiB OTA 正文，下载工具本身、HTTP/TLS 开销及异常重试另计。在线模式在内存中处理所选数据，不落地完整 product 镜像。
