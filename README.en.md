# TickerLight

[中文](README.md) · [Hardware](docs/board.md) · [Architecture](docs/design.md) · [MIT](LICENSE)

A local watchlist with an optional USB status light. Track US, Hong Kong and mainland Chinese equities, set price crossings, schedule one-time events and filter public RSS/Atom headlines. The Chinese dashboard works without hardware or API keys.

![Synthetic replay in TickerLight](docs/dashboard.png)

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

For **OpenD**, sign in to the local client on `127.0.0.1:11111`, install the optional SDK with `.venv/bin/python -m pip install -r requirements-opend.txt`, then start TickerLight. Alternatively pass `--opend-python` with the absolute path to an interpreter with that SDK. No trading unlock is needed. The service polls market states and snapshots approximately every 20 seconds. Intraday charts accumulate minute by minute from connection time without subscriptions or historical quota. Pure OpenD never falls back. Choosing 组合 explicitly routes US/HK to OpenD and Shanghai/Shenzhen to Tencent. Missing permissions, trading halts, unknown sessions and disconnections disable affected price alerts.

Use 新建提醒 for alerts. Calendar times are Beijing time. Subscriptions and schedules run on the real clock, even in replay. Only public HTTPS feeds are supported. Leave the host running and awake. Configuration and the last 100 notifications stay under `~/.tickerlight`. Stop with Ctrl+C.

A Stamp-S3A needs only a data-capable USB-C cable and the [firmware](docs/board.md). Back up and verify the full flash first. Once provisioned, start with `--device`. Tap G0 to explain the light, hold for 0.9 seconds and release for quiet mode. Speech and macOS notifications are opt-in. The default Chinese Q&A uses local rules. Optional Ollama sends only the typed question to a locally hosted model when explicitly selected.

No brokerage accounts, order routing or financial advice. Observe third-party data terms. See [contributing](CONTRIBUTING.md) for tests.
