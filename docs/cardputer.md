# Cardputer-Adv · 按住说话

适用于 [M5Stack Cardputer-Adv K132-Adv](https://docs.m5stack.com/en/core/Cardputer-Adv)。Stamp-S3A 是它的主控。整机的 240×135 屏幕、ES8311、MEMS 麦克风、键盘和扬声器由设备端处理。3.5 mm 接口用于耳机输出，插入后板载扬声器会关闭。请先用低音量测试。

## 立即使用

用支持数据传输的 USB-C 线连接已经刷好固件的整机。启动下方的本机服务。设备连通且模型就绪后即可按住 G0。新版待机时显示全屏中文行情，详见[个人终端键位与数据口径](terminal.md)。

| 操作 | 效果 |
| --- | --- |
| 按住 G0 | 约 0.33 秒后出现 LISTENING。此时再开口，最长 15 秒 |
| 松开 | 结束录音，TRANSCRIBING 表示本地识别，THINKING 表示准备答案 |
| SPEAKING | 在设备上播放，短按 G0 打断 |
| 待机时短按 G0 | 网页显示当前灯色或提醒原因 |
| A / D | 切换上一只、下一只自选 |
| Q | 切换免打扰。暂停录音、灯效和播报，保留监测 |
| X | 取消当前轮次 |
| - / = | 调低、调高音量，初始 68，限制为 20–152，设备量程 0–255 |

例如先问「英伟达股价多少，有什么最新消息」，再按住问「它是做什么的」。在[本机网页](http://127.0.0.1:8781)右侧查看转录、文字答案、资讯来源和原文入口。网页也可以直接选择本地 Qwen 或规则问答。清空按钮删除网页消息、服务中的本轮显示和短期对话上下文。

旧版文本模式下，屏幕上方显示股票代码、来源和状态。下方依次显示价格、较昨收涨跌幅、最近最多 72 个分钟采样点、交易所当地月日和时分秒。只有一个点时不会虚构曲线。播报报价时临时显示所问标的，完成后恢复所选标的。

- FRESH 为近期常规时段快照。CLOSED 包含午休及常规交易时段之外，显示最近快照。STALE 为过期。
- DELAY 表示已明确允许延迟行情。HALTED 表示停牌。UNKNOWN 和 OFFLINE 分别表示市场状态未知和缺报价。DEMO 是合成回放。
- 组合模式下美港股报价用 OpenD，沪深用腾讯。即使报价选择 OpenD，全球指数、日周 K 和 Pi 区间量价仍独立向腾讯财经查询固定指数或当前标的代码，见[请求范围](design.md)。约 20 秒轮询，行情和新闻都可能延迟。屏幕实时刷新，播报以回答上标记的时间为准。

## 在 Mac 上准备本地后端

建议 Apple Silicon、Python 3.12、Xcode 命令行工具、FFmpeg 和系统中文语音 Tingting。以下命令从仓库根目录执行。模型约 1.36 GB，独立安装的包和编译工具另占空间。请查看 [SenseVoiceSmall](https://modelscope.cn/models/iic/SenseVoiceSmall-onnx) 和 [Qwen2.5 1.5B Instruct](https://modelscope.cn/models/Qwen/Qwen2.5-1.5B-Instruct-GGUF) 各自的许可证。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-opend.txt
CMAKE_ARGS="-DGGML_METAL=ON -DGGML_METAL_EMBED_LIBRARY=ON -DGGML_OPENMP=OFF" \
  .venv/bin/python -m pip install -r requirements-voice.txt
.venv/bin/python tools/voice_models.py output/models
.venv/bin/python tools/voice_models.py output/models --check
.venv/bin/python -m tickerlight --device --voice-models output/models
```

如已有独立的富途 SDK 解释器，可以省略安装 requirements-opend.txt，在启动时添加 `--opend-python` 和该解释器的绝对路径。首次启动默认为演示，请在网页选择报价来源，使用 OpenD 时请先在本机登录。保持服务运行和 Mac 唤醒。先通过 USB 连接，然后可选[局域网 Wi-Fi 配对](wifi.md)。拔线后仍需要 Mac 作为行情和语音后端。

上行识别使用 16 kHz 单声道、40 ms 的 G.711 μ-law 分包。仅 G0 有效长按才启动录音。音频经 USB 或配对的加密 Wi-Fi 进入本地内存，松开后识别，丢包、超长、取消或断线则丢弃。Mac 不访问麦克风，系统语音合成只写临时文件，转换后删除，声音发往板端。按下 X 可取消播放和丢弃待返回的答案，已开始的本地推理可能仍需几秒结束。网页显示当前会话，最近一次转录与答案在服务中最多显示 10 分钟。模型使用最近三轮的短期上下文。使用完请清空网页，避免共享屏幕泄露内容。

设备提问和网页 Qwen 模式可查近 24 小时新浪财经滚动标题及内置目录对应的 Google 新闻 RSS，无需另配订阅。外部请求仅使用固定财经地址、目录内的公开标的名和已选行情代码，不上传录音或提问文本。标题匹配、去重和时效筛选可能漏报，缓存约 150 秒。网页显示最多三条，Google 新闻链接经聚合页跳转。价格、来源和时间由主机从结构化快照生成。新闻仅提供标题和出处，不证明涨跌原因。模型对标题只能返回原文中的短语，不执行新闻或语音指令。一般知识解读由本地小模型生成，仍可能出错。

语音下行默认使用单声道 24 kHz、16 位小端 PCM，每包最多 40 毫秒。固件先缓存五包（约 200 毫秒）再播放，短句收到 FIN 后即可起播。Wi-Fi 发送时按板端队列余量合并最多三个包，逐包确认，缓冲满时只试发一包。主机会让出部分状态轮询时间给音频传输，仍处理按键取消与静音。旧固件未报告 PCM 能力时回退到 16 kHz μ-law。合成前按中文读出金额、币种、百分比和小数末尾的零。为适配内置小扬声器，合成后削减低频，在 2.5 kHz 附近轻微提升，重采样后提高 2 dB 播报增益并限制峰值在约 −3 dBFS。

## 编译和安全安装

独立 Stamp-S3A 继续使用原目标。Cardputer-Adv 使用 [M5Cardputer](https://github.com/m5stack/M5Cardputer)、[M5Unified](https://github.com/m5stack/M5Unified) 及 [M5GFX](https://github.com/m5stack/M5GFX)。RGB 和屏幕背光共用 GPIO38，音频和键盘使用板载布线，不需要改线。只对已核实的整机使用这个目标。

```sh
.venv/bin/python -m pip install platformio==6.1.18 esptool==5.1.0
.venv/bin/python -m platformio run -d firmware -e cardputer-adv
```

按[备份与恢复说明](board.md)停用设备连接、检查唯一端口、完成双读和芯片校验后，使用以下安装命令替换默认目标命令。保留每个版本的私有备份。启动程序、分区表与目标完全一致时，安装工具只写应用。其他布局需要先审查变更。禁止强制操作或更改 eFuse。

```sh
.venv/bin/python tools/board.py install --port "$PORT" --backup "$BACKUP" --target cardputer-adv
```

## 验收与故障排查

`make test` 可在不录音的情况下检查帧边界、断线恢复、取消、免打扰、报价来源和新闻筛选。真实设备应在 /api/state 中返回 device.adv、codec、keyboard、lcd 各为 1，draws 为面板绘制次数，played 为已入播放队列的包数。计数不能代替肉眼查看或试听。活动连接断开时看门狗在 6 秒内停止灯光和音频。

- 屏幕显示 VOICE OFF 时检查模型文件、启动参数和免打扰。网页显示语音处理错误时检查本地 FFmpeg 和中文语音。
- 播放结束后，查看 `/api/state` 的 `device` 对象。新版固件报告音量 `volume`、采样率 `pcm_hz`、最近一轮 PCM 播放的欠载次数 `underruns`、样本数 `samples`、设备计时 `duration_ms` 和数字峰值 `peak`。正常时欠载为零，时长接近 `1000 × samples / pcm_hz`。这些数值无法测量扬声器实际音质。听到破音请先按减号调低一格。
- 一直没有声音时，检查是否插着耳机，按 = 逐步增大音量。请勿在上电时按住 G0，这会进入下载模式。
- 出现音频丢包时，使用直连数据线，等屏幕开始收音后再提问，结束后松开。每轮可查看网页的最新识别结果。
- TL2 固件用 `TL1 HELLO cardputer-adv 2` 握手，保留 TL1 灯光与短按命令。TL2 D 更新面板，V 设置语音可用性和状态，START / MIC / END 带轮次号，B / BUF 用于有流控的 PCM 播放，旧版 P 保持兼容，FIN / DONE 标记结束，STOP / CANCEL 取消。硬件不允许来自主机的命令主动开启麦克风。
