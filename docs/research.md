# 今日研究 · Research harness

[桌面](http://127.0.0.1:8781/terminal#today) · [手机效果](today-mobile.png) · [掌机摘要](today-handheld.png) · [可运行样本](../benchmarks/demo.json) · [检查项](../tickerlight/scorecard.py)

先看变化，再试着推翻它。选中一只自选，点「有什么反证？」或说「今日研究」「量能支持吗」「下一步看什么」。追问沿用同一份证据，点「更新」重新取样。研究页只用已有报价、分钟、基准、新闻和财务缓存。想查实时权限、看 K 线或增加自选，仍可切换[原有工作区](terminal.md)。

## Reproduce offline

Run from the repository root with Python 3.12. No accounts, device, feed, model or running server are needed after setup. The example uses synthetic observations. The CLI writes a new private file only when asked.

```sh
make setup PYTHON=python3.12
make benchmark
mkdir -p output
.venv/bin/python -m tickerlight.lab demo --code NVDA --save output/example.json
.venv/bin/python -m tickerlight.lab replay output/example.json --task challenge
.venv/bin/python -m tickerlight.lab verify output/example.json
make run
```

Open [Today](http://127.0.0.1:8781/terminal#today). The replay advances automatically. To match the screenshot exactly, pause a fresh default replay, reset and step forward 38 times to minute 85. The fixed CLI example always uses that minute. Regenerate the public fixture with `PYTHONPATH=. .venv/bin/python benchmarks/generate.py`.

```python
from tickerlight import harness, ledger
from tickerlight.lab import ROOT, read

packet = read(ROOT / "demo.json")
rows = ledger.normalize(packet)
report = harness.run(packet, "US.NVDA", "relative")
assert harness.verify(packet, report)
print(report["answer"], report["comparison"]["members"])
```

The [ledger](../tickerlight/ledger.py) filters by availability, session and source. The [harness](../tickerlight/harness.py) returns structured evidence, counterevidence, gaps and a next check. The [journal](../tickerlight/journal.py) binds follow-ups and renders short speech and a 240 × 135 frame. Local Pi can select a read-only task and request an audit. Deterministic calculations own the numbers. A successful replay checks consistency with the supplied input, not the truth of a provider's data. This is a research aid with no order entry.

## 从观察到追问

1. **观察**　主机按已有权限刷新。组合模式用 OpenD 查美港、腾讯查沪深。纯 OpenD 的研究行情不会自动改源。指数、日周线和多日量价工具的独立请求见[数据边界](terminal.md)。研究不会用回补的分钟数据触发价格提醒。
2. **定格**　主动观察命中或进入研究时，主机截取当前自选和可用参照。研究快照最多缓存 64 份，默认 10 秒内复用。按 ID 追问最长 10 分钟，可能因容量提前淘汰。更换来源、增删自选或重启后需重新取样。
3. **选题与复核**　研究支持 `brief` 概览、`challenge` 反证、`flow` 量价、`relative` 同期、`events` 消息时序、`finance` 财务背景和 `verify` 后续观察。显式意图可直接处理。有本机 Pi 和 Qwen 时可选择角度、复算检查。模型失败时明确请求仍可计算，含糊问题可能要求澄清或转回通用问答。非自选查询沿用原有工具，只有研究快照内的答案支持这里的复算。
4. **呈现**　网页显示滚动涨跌、成交量、同期对照、消息时间线和证据。按住 G0 等待收音后提问，松开后主机生成语音和摘要帧。网页追问和「送到掌机」也会更新临时屏幕，网页不开麦。主机需在线。提醒走独立的预览和确认流程。

## 接口与数据契约

启动服务后，`.venv/bin/python -m tickerlight.lab live --json` 只读本机 8781。也可在本机请求下列接口。POST 需 JSON 和请求头 `X-TickerLight: 1`。

| 接口 | 行为 |
| --- | --- |
| GET /api/research | 当前关注顺序中的第一份报告 |
| GET /api/observations/ | 当前输入快照。末尾附报告 id 可取回指定快照 |
| POST /api/research | 例如 `{"code":"usNVDA","task":"challenge"}`。可附 id 固定证据，或不带 id 并加 `refresh:true` 重读缓存 |
| POST /api/research 带交互字段 | `display:true` 主动送屏。传 code、id 和 text 发起追问，可加 `model:true` 使用已配置的本机模型。返回 answer、review、lens、steps 等，不能处理时可能返回 delegate |

`tickerlight.observations/1` 的 captured_at 和 asof 是 UTC 秒，后者不能晚于前者。rows 中每个标的有唯一市场代码、报价、分钟序列、可选新闻和报告。每个输入块保留 provider、事件时间 event_at、接收时间 fetched_at 和可知时间 known_at。缺少单独的首次可知时间时，保守使用本机接收或本次采集时间。分钟序列整体按组装后可知处理，逐点再检查日期、时间、常规时段和来源。同分钟冲突不取平均。数据包上限 20 个标的，每只最多 400 个分钟点。

`tickerlight.report/1` 中 id 是输入的规范化 JSON 摘要。subject 标明市场、币种、时区、权限和覆盖，queue 表示关注顺序，claims 带来源、时间和方法，series 和 comparison 提供画图数据。refused 表示报价不适合推断。verify 重新计算全份报告。摘要无法证明行情来源或防止有人同时替换输入和报告。

### 如何读数

| 依据 | 计算与边界 |
| --- | --- |
| Q、P | 价格相对昨收的变化、分钟末点距已观测高点的回撤。原始报价，不跨日复权，不外推缺失高点 |
| M、R | 连续 6 个分钟点的首尾收益率。R 取与当日方向相反且绝对值最大的可用五分钟变化。午休和缺分钟重置窗口 |
| V | 剔除仍可能在形成的末分钟和段首点。要求至少 27 个连续点。近 5 分钟均量除以前 20 分钟均量，分母为零或缺量则留空。OpenD 用股，腾讯 A 股用手。成交量不表示资金方向 |
| B | 同市场、同状态，末端相距最多 2 分钟，取共同连续 5–30 分钟的首尾回报差。优先缓存的 SPY 或恒指，缺少时用其他合格同市场自选的中位数，仅一只时直接标名。自选不能代表行业或大盘。用未舍入收益相减，展示值分别四舍五入，单位为百分点 |
| N | 近 24 小时匹配、去重后的标题和原文入口，区分报价前后。标题不执行、不用于证明涨跌原因，也不交给研究模型下指令 |
| F | 可取得的 OpenD 每股营收同比。报告期不同于披露日。只按实际收到时间使用，不回填到历史披露日，不能据此进行历史时点回测 |

优先显示盘中或演示，其次是午休和休市复盘，最后是不可用报价。组内按日涨跌幅绝对值加两倍末五分钟涨跌幅绝对值排序，后者缺失时只用前者。它只衡量自选中变化的幅度，不代表收益预测或组合贡献。

盘中超过 120 秒、延迟、停牌、无权限、来源冲突和未来记录均不能作为新鲜报价。分钟末点落后报价所对应的常规交易时段超过 120 秒时保留报价，暂停量价推断。午休和盘后更新的报价以最近的常规收盘时刻为界。休市快照超过四天也会降级。交易时段来自既有源状态与常规时钟，未覆盖完整的节假日和临时停市日历。未请求、未授权、失败、空返回和无合格记录分别展示。外部新闻可能漏报、延迟或误匹配。

## 可复测结果与限制

- `make benchmark` 使用固定的五标的合成输入和变体，32/32 通过。包含时点、午休、缺口、滞后、冲突、跨市场、权限、误归因、注入、财务可知时间、篡改、歧义追问、文字与语音稿及屏幕帧。CI 同步运行。它验证程序行为，不能衡量真实投资表现或主观音质。
- 可选模型评测按[语音安装指南](cardputer.md)准备本地模型，并用 Node 22.19+ 执行 `npm ci --prefix pi --ignore-scripts`。运行 `.venv/bin/python -m tickerlight.lab benchmark --model-dir output/models`。本机 Qwen2.5 1.5B Instruct 单次独立选工具在[开发题](../benchmarks/router.json)与[补充题](../benchmarks/followups.json)各答对 7/8。两次漏判分别把量价追问当成概览、把闲聊当成消息。评测绕过产品意图修正，结果可能随模型和运行环境变化。这些是自编小样本，不是独立排名或端到端正确率。
- 实盘自选、报价和标题属于本机数据。只有显式传 `--save` 才导出研究包，文件权限 0600，拒绝覆盖。请保留在本机并遵守行情授权。不要公开原始快照、模型、日志或账户资料。服务只应绑定本机，勿向公网暴露 OpenD 和控制接口。
