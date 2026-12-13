# Xiaomi 18 Pro Max (madrid) · Skyward Recovery

这是供离线适配使用的 [Skyward 设备配置](devices/madrid.toml)。尚未生成可启动镜像，不能用于刷机。提取工具只在电脑上读取 ZIP，不连接手机。

## 固件基线

- 国行完整卡刷包 `madrid-ota_full-OS4.0.31.0.XEOCNXM-user-17.0-f68143ee30.zip`
- 本地整包 MD5 为 `f68143ee306dd41504475b13e4698d2c`，用于识别文件。
- OTA 元数据确认设备为 `madrid`，Android 17，SDK 37，A/B 更新。payload 中没有独立的 recovery 分区。
- 原厂 `vendor_boot` 长 134217728 字节，v4 头，4096 字节对齐。下表偏移相对于 ramdisk 区起点，不是分区起点。

| 序号 | 名称 | 类型 | 偏移 | 长度（字节） |
| --- | --- | --- | ---: | ---: |
| 0 | 空 | 1 | 0 | 22411751 |
| 1 | recovery | 2 | 22411751 | 29987841 |
| 2 | 16K | 0 | 52399592 | 23755656 |

## 离线复核

在仓库根目录使用 Python 3.11 及以上版本，假设原厂 ZIP 在上级目录。

```sh
python -m pip install lz4==4.4.5
python tools/stock.py ../madrid-ota_full-OS4.0.31.0.XEOCNXM-user-17.0-f68143ee30.zip
```

默认只校验。加 `--extract` 可在当前目录新建 `stock-madrid-31.cpio`，已有文件不会被覆盖。工具仅支持上述版本，校验 ZIP 前缀、vendor_boot 压缩数据、还原后的分区、recovery 片段和 CPIO 的 SHA-256。没有校验其他分区或 OTA 签名。

原厂 CPIO 为 53385216 字节，包含 `system/bin/recovery`、`system/etc/recovery.fstab` 和 `system/etc/init/hw/init.rc`。它是原厂归档，不能直接启动。

## 硬件依据与限制

只读查询的 M154FF 真机运行 OS4.0.36.0.XEOCNXM，与提取基线不同。平台为 SM8975（art），Virtual A/B，主屏 1208 × 2624，逻辑密度 480。[小米规格页](https://www.mi.com/prod/xiaomi-18-pro-max/specs)给出主屏尺寸。触控模块顺序来自真机 modules.load，31 版 vendor_dlkm 中也能找到这三个文件名。双屏触控映射和驱动在 recovery 内的行为尚未验证。

[Skyward 参考版本](https://github.com/kirklin/skyward/tree/99785c206255ca791ecbda7babbb6be8f42b0d2b) 的 [stock 命令](https://github.com/kirklin/skyward/blob/99785c206255ca791ecbda7babbb6be8f42b0d2b/crates/skyward-pack/src/main.rs#L198-L222) 要求独立 recovery 分区，因此配置有意省略 `[stock]`。后续需适配 vendor_boot v4 的片段打包，离线验证其余片段、DTB、bootconfig、分区容量和签名，并审查安装与更新路径。

当前配置不请求额外挂载、sysfs 写入或厂商脚本。上游[时钟代码](https://github.com/kirklin/skyward/blob/99785c206255ca791ecbda7babbb6be8f42b0d2b/crates/skyward-sys/src/clock.rs)仍会独立访问 persist，空挂载列表不能保证完全隔离。未确认启动安全及 persist 零写入前，只做离线分析。解密、无线网络、振动和系统更新均未验证。

## 背屏状态页（实验性）

[Skyward 补丁](patches/skyward-madrid.patch)针对上面固定的上游版本，沿用 Skyward 的 AGPL-3.0-or-later 许可。仅放入设备 TOML 不会启用背屏。补丁只在设备代号为 madrid 时选择两个 DSI 输出。以下数据来自 36 版系统的 DRM、SurfaceFlinger 和 InputReader 只读查询，尚未在 31 版 Recovery 中确认。

| 屏幕 | DRM 模式 | Android 逻辑尺寸 | 端口 | 触控设备 |
| --- | --- | --- | --- | --- |
| 正屏 | DSI-1 1208×2624 | 1208×2624 | 147 | Xiaomi_Touch_Input_0 |
| 背屏 | DSI-2 596×976 | 976×596，顺时针 90° | 148 | Xiaomi_Touch_Input_1 |

背屏只显示 Skyward、时间和可用的电量，充电或充满时显示加号。它随正屏熄灭，唤醒后重新绘制。背屏不接收恢复操作，不复制正屏上的解密输入、文件列表或终端内容。无法取得独立显示资源时保留正屏。未写入背光节点，实际亮度、驱动兼容性和休眠唤醒仍需验证。

在设备树根目录执行以下离线检查，需要 Git、Python、Rust 1.100.0 和包含固定提交的 Skyward 仓库。脚本在临时目录应用补丁，提取实际 Rust 函数验证旋转和输入路由，不修改上游工作区。

```sh
python tools/test_rear.py ../skyward-upstream
```

若要在独立的 Skyward 源码副本中集成，先确认 HEAD 为上述固定提交，再在该副本根目录执行以下命令。这里假设两个仓库目录同级。下列步骤仅修改主机源码，不能生成可用镜像。

```sh
git apply --check ../device_xiaomi_madrid/patches/skyward-madrid.patch
git apply ../device_xiaomi_madrid/patches/skyward-madrid.patch
```

## Beta 1 双屏诊断程序

[独立入口](beta/madrid-beta.rs)仅用于 31 版离线镜像实验。保留完整 Skyward 的原始构建入口。应用上面的背屏补丁后，可以在独立的 Skyward 副本根目录中编译诊断程序。需要上游指定的 Rust、cargo-ndk 与 NDK r29。

```sh
mkdir -p crates/skyward/src/bin
cp ../device_xiaomi_madrid/beta/madrid-beta.rs crates/skyward/src/bin/madrid-beta.rs
cargo ndk -t arm64-v8a --platform 30 build --locked --release -p skyward --bin madrid-beta
```

诊断程序显示主屏触点、背屏电量和启动后经过的分秒。空闲 60 秒后尝试关闭两块屏幕，接收输入后尝试恢复。它只使用已有输入设备，不主动加载触控模块，设备缺失时可能无法通过触摸唤醒。

此入口不分派原厂恢复命令，不处理或清除 misc 请求，不启用 Skyward 的安装、重置、解密、自动挂载、时钟校准或 USB 服务。归档保留原厂 init 和属性，替换 system/bin/recovery 并加入配置与字体。原厂服务和驱动的行为未在真机验证，未排除重复进入 Recovery、跨版本不兼容或对 persist 的间接写入风险。仅限离线检查，禁止刷写和启动。
