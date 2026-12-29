# TickerLight OS · 掌上投资终端

## 让 Agent 直接查行情和做研究

**[打开 TickerLight 网站](https://tickerlight-mcp.jimmywang000.chatgpt.site/)** · 登录后创建个人密钥。添加远程 MCP 时选择 Streamable HTTP，认证选择 Bearer Token，粘贴密钥。无需自行部署。

```text
https://tickerlight-mcp.jimmywang000.chatgpt.site/api/mcp
```

[接入指南](docs/remote.md) · [配置模板](examples/mcp-remote.json) · [因子与另类数据](docs/signals.md) · 云端 24 个只读工具。

[全球产业对比](https://tickerlight-mcp.jimmywang000.chatgpt.site/global) · [跨市场 MCP 与数据口径](docs/global.md)。从芯片、汽车、电力到贸易和港口，按共同月份或年份比较。商品明细基于欧盟申报的伙伴贸易。

[产业数据](https://tickerlight-mcp.jimmywang000.chatgpt.site/industry)提供香港进出口、集装箱吞吐量、电力消耗和日本半导体出货量。每天检查官方月表，支持对齐月份、下载 JSON 和[通过 MCP 复算](docs/industry.md)。

[香港私家车首次登记](https://tickerlight-mcp.jimmywang000.chatgpt.site/auto)可切换品牌及燃料类型，查看登记量、同比与份额，或用 `hk_car_registrations` 获取同一份月度快照。

[本地日行情分析](https://tickerlight-mcp.jimmywang000.chatgpt.site/private)可以读取已获许可的 CSMAR 和 RESSET 格式 CSV，计算价格变动、回撤和恢复时间。云端仅提供[字段对照](docs/remote.md#日行情字段与本地分析)。

可直接在[数据研究](https://tickerlight-mcp.jimmywang000.chatgpt.site/#lab)比较股票，或让 Agent「比较 NVDA、AMD、MSFT 的 20 日收益和波动率，再核对英伟达的关注度变化并复算」。公开数据可能延迟。

### 可选本机接入

**[TickerLight MCP](docs/mcp.md)** 提供 11 个只读工具。复制[客户端配置](examples/mcp.json)即可接入。无需运行网页、接掌机或配置模型。默认用公开行情，可选本机 OpenD。安装 uv 和 Git 后，用一条命令验证研究、反证和复算。

```sh
uvx --python 3.12 --from git+https://github.com/JimmyWangJimmy/tickerlight.git@main tickerlight-mcp --check
```

## 今日研究

**今天，自选里哪件事值得再看一眼？**

打开[今日研究](http://127.0.0.1:8781/terminal#today)，先看变化，再看哪里说不通。图里的合成样本涨了 2.93%，但近 5 分钟均量只有此前 20 分钟的 56%。点「研究依据」核对时间、公式和对照标的，追问「有什么反证」，或把摘要送到掌机。

![今日研究 · 合成回放](docs/today.png)

[研究 Harness 与数据接口](docs/research.md) · [手机](docs/today-mobile.png) · [掌机摘要](docs/today-handheld.png) · [合成数据](benchmarks/demo.json)

完成下方安装后，运行 `make benchmark` 离线复测 32 个场景。运行 `.venv/bin/python -m tickerlight.lab demo --code NVDA --task challenge` 查看反证。无需行情账户、模型或硬件。

[English](README.en.md) · [硬件与恢复](docs/board.md) · [数据与规则](docs/design.md) · [参与开发](CONTRIBUTING.md)

在[桌面控制台](http://127.0.0.1:8781/terminal#desk)的「随时问答」输入「给我看腾讯的走势」，再追问「那回撤呢」。G0 语音、控制台问答和掌机共用同一份临时图表。详见[对话看图](docs/terminal.md#直接提问和看图)。

在本机跟踪美股、港股和沪深 A 股，设置价格异动、重要日程与新闻关键词。网页可以独立使用。接上 M5Stack Stamp-S3A 后，桌面上的一颗灯就能提示你何时回来看看。

[自选行情大图](docs/terminal.png)

[掌机体验截图](docs/handheld.png) · [手机布局](docs/terminal-mobile.png) · [掌机键位和数据口径](docs/terminal.md) · [配对 Wi-Fi](docs/wifi.md) · [验收清单](docs/acceptance.md)

在 Cardputer-Adv 按 **1–6** 查看行情、全球、新闻、对话、提醒和情绪。按 **/** 输入代码，按住 **G0** 等待 LISTENING 后提问。掌机采音、显示和播报，配对主机执行模型、行情和新闻查询。无线使用也要保持主机在线。

试试「研究一下三个 Q」「它跑赢大盘了吗」「最近五天成交量有没有跟上」「换成腾讯，离高点多远」「那茅台呢」。问「涨到 520 提醒我」会显示具体标的、来源和阈值，只有核对后按回车或点击确认才保存。演示模式下可以试用已有自选及提醒，不混入真实指数、日线或内置行情新闻。已配置的 RSS 和日程仍按真实时钟运行。

## 个人投资终端

**Pi Agent**　通过本机 Qwen 调用只读研究工具，按追问查行情、核实新闻并选择掌机图表。Node.js 22.19+，运行 `npm ci --prefix pi --ignore-scripts`。[设置与边界](docs/agent.md#pi-agent-本地模式)

**掌机研究助手**　按 B 或说「QQQ 简报」。板端对照 QQQ 和 SPY，主机结合 OpenD、公开标题和本地 Qwen 组织汇报。N 查看同期样本，M 看新闻，I 离线回看数字卡，V 按需朗读。[使用方法与设备分工](docs/agent.md)。

**主动观察** 会筛选自选中的价格异动、成交量变化与重要公司报道。按住 G0 问「今天有什么值得关注的」，再问「消息后怎么走」。[查看筛选逻辑、隐私和限制](docs/terminal.md#主动观察)。

启动服务后，点[桌面控制台](http://127.0.0.1:8781/terminal#desk)切换自选，悬停、触摸或用左右键逐点查看价量。点[掌机体验](http://127.0.0.1:8781/terminal#device)操作虚拟键盘、对照真实屏幕。进入[专业视图](http://127.0.0.1:8781/terminal#pro)后，用 / 查找视图，点开一屏同步到掌机。支持市场广度、同市场比较、事件针、财务指标和假设压力测试等。详见[键位、数据和计算口径](docs/terminal.md)。

## Cardputer-Adv 按住说话

使用 [Cardputer-Adv 语音与屏幕指南](docs/cardputer.md) 安装专用固件和本地模型。按住 G0 等待 LISTENING，在设备上说话，松开提问。用 A / D 切换自选，Q 免打扰，X 取消。麦克风和扬声器都在设备上，Mac 通过 USB 或[配对后的 Wi-Fi](docs/wifi.md) 提供本地模型、行情和新闻。独立 Stamp-S3A 保留原来的灯光交互。

## 先试一分钟

需要 Python 3.11 或 3.12。推荐 macOS，浏览器界面与模拟回放也可以在 Linux 运行。无需账户、密钥、模型或开发板。

```sh
git clone https://github.com/JimmyWangJimmy/tickerlight.git
cd tickerlight
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m tickerlight
```

打开 [本机控制台](http://127.0.0.1:8781)。端口被占用时可加 `--port 8789`。默认是**演示回放**，每 6 秒推进 1 个模拟分钟。点击右上角可选择富途 OpenD、组合模式或腾讯财经。

1. 用「我的自选」旁的加号添加代码，例如 `US.AAPL`、`HK.00700`、`SH.600519`、`SZ.300750`。点击一行即可改变灯跟踪的标的。分时图可悬停读数。
2. 点击「新建提醒」。价格可选择股价、相对昨收涨跌幅或 5 分钟涨跌幅，上穿或下穿阈值才提示。日程按北京时间设置标题、时间和提前量。订阅接受公开 RSS / Atom 地址与标题关键词。
3. 在右侧问「苹果股价多少」「哪只涨幅最大」「为什么亮灯」「接下来有什么事件」。本地规则会引用行情来源、时间或你的提醒记录。输入框常驻，问答不写入磁盘。
4. 在设置中调整亮度和涨跌配色，或点「测试一次提醒」。琥珀色快闪 12 秒后恢复，免打扰仍记录触发。语音和桌面通知默认关闭。

![添加新闻关键词提醒](docs/alerts.png)

### 用本机 OpenD 看行情

先按[富途文档](https://openapi.futunn.com/futu-api-doc/quick/opend-base.html)启动 OpenD 并自行登录，保持监听地址为 `127.0.0.1:11111`。安装可选 SDK 后启动服务。

```sh
.venv/bin/python -m pip install -r requirements-opend.txt
.venv/bin/python -m tickerlight
```

如果已有安装 SDK 的独立 Python，可以通过 `--opend-python` 指定该解释器的绝对路径。无需交易解锁。下表列出自选报价及对应价格提醒的来源。

| 模式 | 美股、港股 | 沪深 A 股 |
| --- | --- | --- |
| 富途 OpenD | 本机 OpenD | 本机 OpenD |
| 组合 | 本机 OpenD | 腾讯财经 |
| 腾讯财经 | 腾讯财经 | 腾讯财经 |

OpenD 读取快照和交易状态。终端对自选分批短暂订阅常规盘分时或未复权的一分钟 K 线，每批最多 4 只。美股优先一分钟 K 线。输入「QQQ 分时」也可临时查询非自选标的。只用实时订阅，不占历史 K 线额度，关闭请求上下文后由 OpenD 按其规则释放订阅额度。无可用分钟数据时只显示同源快照，缺口不插值。组合模式的沪深分时从腾讯财经回填。约每 20 秒轮询，取决于网络和权限。无权限、休市、停牌、状态不明或断线时暂停相应价格提醒，不自动切源。选择 OpenD 时，自选报价及其价格提醒不会自动切换到腾讯。组合模式需明确选择，切换会重建价格基线。

**独立的研究数据请求**　选择富途 OpenD 后，全球指数、日周 K 和区间量价仍会按需访问腾讯财经。报价源选择只管快照、分时和基于快照的价格提醒。

| 何时访问 | 发给腾讯财经的公开代码 |
| --- | --- |
| 打开掌机或网页的「2 全球」 | 向 `qt.gtimg.cn` 发送固定的 `sh000001`、`sz399001`、`hkHSI`、`us.IXIC`、`us.INX`、`us.DJI` |
| 选择日 K 或周 K，或 Pi 调用区间量价工具，例如问「近五日量价」 | 向 `web.ifzq.gtimg.cn` 发送当前图表或研究标的代码，例如 `hk00700`、`sh600519`、`sz300750`。美股会先向 `qt.gtimg.cn` 查询挂牌后缀，例如 `usQQQ`，再用 `usQQQ.OQ` 请求日线。周 K 在本机由日线汇总 |

这些图表请求不发送提问原文、录音、账户或持仓，不会触发价格提醒。新闻、财报、利率和用户配置的 RSS 有各自的数据来源。详情见[数据与规则](docs/design.md)。

### 复现一次价格越线

关闭原服务或另用端口，再用独立的临时目录运行示例。每次复制到新目录可避免旧的冷却状态影响验证。

```sh
DEMO_HOME=$(mktemp -d)
cp examples/state.json "$DEMO_HOME/"
.venv/bin/python -m tickerlight --port 8789 --home "$DEMO_HOME"
```

打开 [示例控制台](http://127.0.0.1:8789)，暂停演示，点来源中的「重播」，再点两次「下一分钟」。英伟达的模拟价格会从 139.95 到 139.71，下穿示例阈值 139.83。此时点「为什么亮灯」，也可以在「历史」中查看记录。所有数值均为合成示例。

## 接上实体灯

先按[安全烧录步骤](docs/board.md)备份并核验板上内容。使用一根支持数据传输的 USB-C 线即可，无需外接灯或杜邦线。点击控制台「仅预览」连接，或在启动时加 `--device`。请只连接一台目标模块。

- 正常呼吸时，颜色表示涨跌，波动改变节奏，涨跌幅和相对量能改变亮度。蓝灰色表示暂无有效报价。
- 自选规则、日程或订阅可以临时抢占显示。独立 Stamp-S3A 短按 G0 查看原因，长按至少 0.9 秒后松开切换免打扰。Cardputer-Adv 使用 G0 按住说话，Q 切换免打扰。
- 服务失联 6 秒，固件熄灯。无硬件时，点击网页里的灯预览同样能解释原因。

## 使用边界

- 本机服务需要运行且电脑保持唤醒。关闭网页不影响后台检查。Ctrl+C 停止前台服务。没有云端托管，不保证每个报价或每条新闻都能被捕获。
- 腾讯财经公开网页接口可能变更、限流或延迟。默认超过 2 分钟的报价仅供回看。可显式允许最多 20 分钟延迟提醒。休市、无效报价及中断后的首个样本不触发。详见[交易时段与误差](docs/design.md)。切换演示和真实行情时，规则会保留，价格基线重建，请复核阈值。
- 默认回放不访问行情网络。启用真实快照会向数据方请求自选代码，启用订阅会访问你添加的来源。日程和 RSS 使用真实时钟，**即使在演示模式也会运行**。使用者应遵守数据提供者的访问与使用条款。
- 规则、偏好与最近 100 条记录保存在 `~/.tickerlight/state.json`。服务仅监听回环地址，不提供账户、持仓或交易操作。不要将端口暴露到公网。请使用公开订阅地址，不要在 URL 中填写令牌。
- 可选通用问答需自行运行本机 Ollama 并安装本地模型。例如加 `--ollama qwen2.5:7b`，再点输入框下方切换。模型模式只向本机 11434 端口发送你输入的文字，不附带订阅、行情或记录。请使用离线模型，答案未经核实。默认规则问答无需大模型。
- 本项目仅用于信息展示和提醒，不提供投资建议，不自动交易。MIT 许可只覆盖项目代码与原创材料，不授予行情或新闻再分发权。
