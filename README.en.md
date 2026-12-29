# TickerLight

## Research from an MCP client

**[Open TickerLight](https://tickerlight-mcp.jimmywang000.chatgpt.site/)** · Sign in and create a personal key. Choose Streamable HTTP and Bearer Token in your MCP client. No local installation or self-hosting required. [Setup guide](docs/remote.md)

```text
https://tickerlight-mcp.jimmywang000.chatgpt.site/api/mcp
```

[Remote config](examples/mcp-remote.json) · [Research lab](https://tickerlight-mcp.jimmywang000.chatgpt.site/#lab) · 24 hosted tools including [factors, attention, developer activity and margin disclosures](docs/signals.md). Public data may be delayed.

[Global comparisons](https://tickerlight-mcp.jimmywang000.chatgpt.site/global) · [Data definitions and MCP](docs/global.md). EU-reported product trade, electricity and annual economic indicators across markets.

[Monthly industry dashboard](https://tickerlight-mcp.jimmywang000.chatgpt.site/industry) · Hong Kong merchandise trade, container throughput, electricity use and Japanese semiconductor shipments. [Methods and sources](docs/industry.md).

[Analyze authorized CSV files in your browser](https://tickerlight-mcp.jimmywang000.chatgpt.site/private). The hosted tool `research_schema` describes common CSMAR and RESSET daily export columns. No subscription data is hosted.

### Optional local setup

**[TickerLight MCP](docs/mcp.md)** exposes 11 read-only tools over stdio. Copy the [client config](examples/mcp.json). No dashboard, device, account or model required. Public data by default, optional local OpenD. With Git and uv installed, exercise a real client round trip.

```sh
uvx --python 3.12 --from git+https://github.com/JimmyWangJimmy/tickerlight.git@main tickerlight-mcp --check
```

## Today

**TickerLight OS for Cardputer-Adv** combines a handheld quote display with a host-side research workspace. The [desktop](http://127.0.0.1:8781/terminal) works on synthetic replay without hardware. [Mobile layout](docs/terminal-mobile.png) · [Handheld screenshot](docs/handheld.png).

[Today](http://127.0.0.1:8781/terminal#today) surfaces a change, the evidence against it and what to check next. In this synthetic example the stock gained 2.93% since the previous close, yet average volume over the last five completed minutes was only 56% of the preceding twenty-minute average. Inspect the evidence, challenge the reading or send a short version to the handheld.

![Today on synthetic replay](docs/today.png)

[Research harness and API](docs/research.md) · [Mobile](docs/today-mobile.png) · [Handheld](docs/today-handheld.png) · [Quote workspace](docs/terminal.png)

After setup, run `make benchmark` for 32 offline checks and `.venv/bin/python -m tickerlight.lab demo --code NVDA --task challenge` for a counterargument. No feed, account, model or hardware required. The UI and research answers are in Chinese.

In the [desktop workspace](http://127.0.0.1:8781/terminal#desk), hover, touch or focus the chart and use the arrow keys to inspect price and volume. The [handheld workspace](http://127.0.0.1:8781/terminal#device) mirrors the local screen. Its keys send real navigation actions, while the on-screen G0 opens a text prompt and never records audio. The [professional workspace](http://127.0.0.1:8781/terminal#pro) contains the customizable chart grid.

On the handheld, use keys 1–6 for quotes, indices, headlines, conversation, alerts and breadth. A/D change watch items. W/S change the chart interval or move the selection. Slash starts a ticker lookup. Hold G0 until LISTENING, then release to send. Enter confirms a visible alert preview and X cancels. Q toggles quiet mode. The paired host needs to stay awake for Wi-Fi, speech, quotes and notifications.

The local Chinese Pi assistant compares up to four symbols, requests clarification when a follow-up is ambiguous and keeps selected context for ten minutes. The selected quote provider drives alerts. Requesting global indices, daily/weekly charts or multi-day price and volume analysis separately queries Tencent Finance with public instrument codes. Those series never enter the alert engine. News is headline evidence only. No order entry or account tools.


[中文](README.md) · [Hardware](docs/board.md) · [Architecture](docs/design.md) · [MIT](LICENSE)

A local watchlist with an optional USB status light. Track US, Hong Kong and mainland Chinese equities, set price crossings, schedule one-time events and filter public RSS/Atom headlines. The Chinese dashboard works without hardware or API keys.

Ask a watchlist question in Chinese using G0 or the terminal command bar. The device shows a temporary chart with the answer. Say “返回原页” or press 0 to restore the dashboard. See [visual Q&A](docs/terminal.md#直接提问和看图).

![Synthetic replay in TickerLight](docs/dashboard.png)

## Personal terminal

**Local Pi Agent** uses the existing Qwen model to call read-only market, news, analysis and chart tools. Install Node.js 22.19+ and run `npm ci --prefix pi --ignore-scripts`. [Setup and limits](docs/agent.md#pi-agent-本地模式) (Chinese).

**On-device research controls**　Press B to research QQQ against SPY. The Cardputer selects a review plan and keeps a ten-minute snapshot. OpenD, news and Qwen run on the paired host. Use N for peers, M for headlines, I for cached figures and V for speech. [Protocol and limits](docs/agent.md) (Chinese).

**Watchlist briefings** surface unusual moves, volume and company headlines. Hold G0 and ask “今天有什么值得关注的”, then “消息后怎么走” for a before-and-after view. Automatic previews are silent. [Method and limits](docs/terminal.md#主动观察) (Chinese).

Open the [local terminal](http://127.0.0.1:8781/terminal) after starting the service. Press / for the command list. Choose six views for the desktop and send any view to the Cardputer-Adv. The [terminal guide](docs/terminal.md) covers data sources, controls and calculations. Portfolio views use hypothetical weights. No brokerage account is accessed.

## Cardputer-Adv

The optional [Cardputer-Adv build](docs/cardputer.md) uses the device microphone, LCD and headphone or speaker output. Hold G0 until LISTENING, then speak and release. Local SenseVoice and Qwen inference runs on the Mac over USB or [paired Wi-Fi](docs/wifi.md). A / D change symbols, Q toggles quiet mode and X cancels. Standalone Stamp-S3A controls remain unchanged.

## Run

Use Python 3.11 or 3.12 on macOS or Linux. The web UI has no build step.

```sh
git clone https://github.com/JimmyWangJimmy/tickerlight.git
cd tickerlight
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m tickerlight
```

Open [localhost](http://127.0.0.1:8781). The default is a deterministic **synthetic replay**. Use the top source selector to opt into Futu OpenD, a fixed combination of providers, or read-only Tencent snapshots. Codes include US.NVDA, HK.00700, SH.600519 and SZ.300750. The service sends those symbols to the data provider. The public endpoints have no availability or timeliness guarantee. Quotes older than two minutes cannot trigger alerts unless you opt into a maximum delay of twenty minutes. Normal session windows do not model every holiday or early close.

For **OpenD**, sign in to the local client on `127.0.0.1:11111`, install the optional SDK with `.venv/bin/python -m pip install -r requirements-opend.txt`, then start TickerLight. Alternatively pass `--opend-python` with the absolute path to an interpreter with that SDK. No trading unlock is needed. The service polls market states and snapshots approximately every 20 seconds. Charts fetch regular-session data for the watchlist using short RT_DATA or unadjusted K_1M subscriptions (up to four symbols per batch). Explicit intraday previews such as QQQ 分时 can request a single additional symbol. In mixed mode, mainland backfill uses Tencent. The quote context closes after each request. Collected snapshots remain available when minute data is missing. No historical K-line quota is used. In OpenD mode, quotes and the price alerts they drive never fall back to Tencent. Choosing 组合 explicitly routes US/HK to OpenD and Shanghai/Shenzhen to Tencent. Missing permissions, trading halts, unknown sessions and disconnections disable affected price alerts.

**Separate research requests apply even in OpenD mode.** Opening the Global page on the handheld or web sends the fixed codes `sh000001`, `sz399001`, `hkHSI`, `us.IXIC`, `us.INX` and `us.DJI` to Tencent Finance at `qt.gtimg.cn`. Daily and weekly views and Pi's multi-day price/volume tool (including a five-day study) request daily bars from `web.ifzq.gtimg.cn` for the displayed or researched instrument, for example `hk00700`, `sh600519` or `sz300750`. For US instruments the host first looks up the venue at `qt.gtimg.cn` (e.g. `usQQQ`) and requests bars using the qualified symbol (e.g. `usQQQ.OQ`). The host aggregates weeks locally. These requests exclude raw questions, audio, accounts and positions. The results never trigger price alerts. News, fundamentals, interest rates and configured feeds have separate sources.

Use 新建提醒 for alerts. Calendar times are Beijing time. Subscriptions and schedules run on the real clock, even in replay. Only public HTTPS feeds are supported. Leave the host running and awake. Configuration and the last 100 notifications stay under `~/.tickerlight`. Stop with Ctrl+C.

A Stamp-S3A needs only a data-capable USB-C cable and the [firmware](docs/board.md). Back up and verify the full flash first. Once provisioned, start with `--device`. Tap G0 to explain the light, hold for 0.9 seconds and release for quiet mode. Speech and macOS notifications are opt-in. The default Chinese Q&A uses local rules. Optional Ollama sends only the typed question to a locally hosted model when explicitly selected.

No brokerage accounts, order routing or financial advice. Observe third-party data terms. See [contributing](CONTRIBUTING.md) for tests.
