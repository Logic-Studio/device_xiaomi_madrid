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

设备 TOML 不请求额外挂载、通用 sysfs 写入或厂商脚本。完整界面的主屏模式请求见下文。上游[时钟代码](https://github.com/kirklin/skyward/blob/99785c206255ca791ecbda7babbb6be8f42b0d2b/crates/skyward-sys/src/clock.rs)仍会独立访问 persist，空挂载列表不能保证完全隔离。未确认启动安全及 persist 零写入前，只做离线分析。解密、无线网络、振动和系统更新均未验证。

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

## 完整界面触控排查（Touch01，离线候选）

31 版 vendor_dlkm 中的 xiaomi_touch 驱动通过 enable_touch_raw 接收十进制整数，处理函数选择触控 ID 0。两个 Goodix 模块都有原始采样处理函数。是否处于原始采样模式、控制器是否已注册和固件是否成功加载，仍需 Recovery 日志确认。

完整 UI 的 Madrid 补丁只接受主屏 Xiaomi_Touch_Input_0 的多点输入，即使驱动未设置 DIRECT 标志。背屏设备仍被排除。主屏已打开且亮屏时，补丁向 /sys/class/touch/touch_dev/enable_touch_raw 请求模式 0。请求由 UI 轮询触发，初次及约 1 秒、3 秒各一次，收到触控报告即停止。熄屏或重新绑定设备后重置。请求失败不会终止界面。该逻辑独立于 TOML 的通用 writes 列表，也不从 Beta 1 诊断入口调用。

日志中可查找以下信息。

- no touch panel came up 表示未绑定输入设备，优先检查 vendor_dlkm、模块加载错误和设备权限。
- madrid: main touch coordinate request 表示主屏设备已绑定。Ok 只表示内核接受了写入，不能证明控制器已就绪。
- madrid: main touch reports received 表示输入层收到了触控报告，不记录坐标。此时若页面仍无响应，需继续检查事件分派。

完整 Recovery 仍可处理 misc 自动任务并访问 persist。仅用于离线验证，不能据此判断启动安全或确认触控恢复。
