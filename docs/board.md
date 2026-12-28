# Stamp-S3A · 安装与恢复

本项目适配独立的 M5Stack Stamp-S3A（ESP32-S3FN8，8 MiB XMC）。仅用 USB-C 数据线连接。正面 USB 接口朝下，金色圆孔上方是 G0。G0 也是启动配置脚，正常上电时松开。按住 G0 接通 USB，通电后松开，可以进入下载模式。

| 板载功能 | 引脚 | 行为 |
| --- | --- | --- |
| RGB 供电与 FPC 背光 | GPIO38 | 输出高电平，等待 10 ms |
| WS2812B-2020 | GPIO21 | RMT 800 kHz，GRB 顺序 |
| G0 | GPIO0 | 上拉输入，低有效，双边沿消抖 30 ms |
| USB Serial/JTAG | GPIO19 / GPIO20 | USB-C 内部连接，无需跳线 |

参考 [M5Stack 产品页](https://docs.m5stack.com/en/core/Stamp-S3A)、[官方引脚图](https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1150/S007-V033_PinMap_01.jpg) 和 [Espressif 读写说明](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/esptool/basic-commands.html)。

## 准备

在仓库根目录完成 README 的虚拟环境步骤，关闭设备连接和串口监视器。先完成编译再操作硬件。首次构建会下载工具链。

```sh
.venv/bin/python -m pip install platformio==6.1.18 esptool==5.1.0
make firmware
.venv/bin/python -m serial.tools.list_ports -v
```

把 `PORT` 设为你的目标串口。macOS 示例使用占位符，必须替换。脚本要求 USB VID/PID 303a:1001、USB 序列号等于芯片 MAC、芯片及安全状态匹配，仅接受已验证的 XMC 型号和 Flash 状态。其他硬件版本会停下。遇到安全启动、加密、状态异常或读取错误，请停止操作。不要使用强制覆盖、全片擦除或写 eFuse。

## 备份并安装

```sh
PORT=/dev/cu.usbmodemXXXX
.venv/bin/python tools/board.py backup --port "$PORT"
```

工具在主目录下新建私有目录，使用 115200 两次完整读取，校验长度、字节、芯片摘要并保存 SHA-256。可能需要数十分钟。等待 Verified 字样。保持连接，勿让原固件重新启动写入数据。将下方示例路径替换成刚才输出的路径。

```sh
BACKUP="$HOME/.tickerlight-backups/REPLACE_WITH_VERIFIED_FOLDER"
.venv/bin/python tools/board.py install --port "$PORT" --backup "$BACKUP"
```

安装命令在启动程序和分区表完全一致时只写应用，否则会覆盖启动程序、分区表和应用。它首先比对当前完整 Flash 与本次备份，再校验新镜像与分区布局。写入后逐段复核并重启。启用真实硬件前确认原始备份留在仓库之外。备份可能含私密配置，禁止提交或发给他人。每次升级时先重新备份当前状态，保留最初的原厂或原用户镜像。

| 起始地址 | 内容 |
| --- | --- |
| 0x0000 | bootloader |
| 0x8000 | partition table |
| 0x10000 | 3 MiB factory app |
| 0x410000 | NVS，24 KiB |
| 0x420000 | coredump，64 KiB |

不要用通用 upload 目标代替安装脚本。新分区布局与原固件可能不同，启动时会使用新的数据区。未覆盖的区域仍可能包含原数据。不要将烧录视作安全抹除。

## 还原整片镜像

**以下命令会覆盖当前全部 8 MiB 内容。** 先保存要保留的新内容，选择想要恢复的那一份经过验证的备份目录，关闭串口连接。请保持供电稳定。

```sh
.venv/bin/python tools/board.py restore --port "$PORT" --backup "$BACKUP"
```

仅支持本脚本创建的同一设备备份。脚本校验设备、备份及 SHA-256，再从地址 0 写回完整镜像，校验成功后复位。若端口变化，重新枚举。若连不上，按上文操作进入下载模式。不要直接使用来源不明的镜像。
