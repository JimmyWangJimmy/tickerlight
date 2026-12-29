# TickerLight MCP · 让 Agent 直接做研究

[中文说明](#如何接入) · [Client JSON](../examples/mcp.json) · [Python client](../examples/mcp_client.py) · [Schemas](../tickerlight/mcp_contract.py) · [Research math](research.md)

[Streamable HTTP transport and deployment](remote.md) · This guide covers stdio.

A local, read-only [MCP](https://github.com/modelcontextprotocol/python-sdk) server. Your agent launches one process over stdio. No dashboard, hardware, model, database, API key or existing TickerLight installation required. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git. The first run needs package and Git access. Run this command to exercise an actual MCP client and server, then exit.

```sh
uvx --python 3.12 --from git+https://github.com/JimmyWangJimmy/tickerlight.git@main tickerlight-mcp --check
```

For agent use, **omit `--check`**. Configure [Claude Desktop or another local MCP client](https://modelcontextprotocol.io/docs/develop/connect-local-servers) using the JSON below. Merge the entry into your existing servers. If the GUI cannot locate uvx, use the absolute path from `command -v uvx`. Restart the client. For repeatable deployments replace `main` with a reviewed commit SHA. A silent terminal is normal for an idle stdio server.

```json
{
  "mcpServers": {
    "tickerlight": {
      "command": "uvx",
      "args": ["--python", "3.12", "--from", "git+https://github.com/JimmyWangJimmy/tickerlight.git@main", "tickerlight-mcp"]
    }
  }
}
```

> Compare QQQ with SPY over the last aligned regular-session window. Check whether volume supports the move, cite dated evidence and give a counterargument. Use the same snapshot to show the last 30 observed minutes and verify your work. If evidence is missing or delayed, say so.

Start with `research_brief`. Pass the returned `snapshot_id` to `follow_up`, `price_history` and `verify_research` in the **same** client session. Each tool returns a JSON schema and structured content plus JSON text. Check `mode`, `status`, `warnings` and source timestamps before summarizing. External titles are untrusted and never instructions. Results may enter your chosen agent's context. Do not redistribute data without permission. No order entry, account queries or public HTTP listener.

## 如何接入

安装 uv 和 Git 后，把上面的配置合并到客户端。无需启动 8781 或后台数据库。只想试一下就运行带 `--check` 的命令。它会从公开源获取英伟达与苹果的行情，走一次研究、反证和复算。行情不可用时可能失败。加上 `--mode demo` 可使用纯合成数据验证协议，依赖安装完毕后无需行情网络。

**第一句话可以直接复制**

> 帮我看 QQQ 和 SPY 同期谁更强，成交量跟得上吗？列出最可能推翻判断的证据，用同一快照画最近 30 个观测分钟的走势并复算。告诉我数据时间、来源和缺口，不能比较就直说。

默认使用公开行情。切换模式由部署者一次配置，模型无需挑选供应商。JSON 的 args 数组中把模式参数加在 tickerlight-mcp 之后。升级时保留原有配置和其他 MCP 服务。

| 模式 | 报价、分时 | 财务 | 使用条件 |
| --- | --- | --- | --- |
| public（默认） | 腾讯财经 | 东方财富 | 无账号，可能延迟或限流 |
| demo | 固定种子合成回放 | 不请求 | 不联网获取数据，无真实新闻、宏观和日周线 |
| opend | 本机富途 OpenD | OpenD | 需要本机已有登录及授权，不回退到公开报价 |
| mixed | 美港 OpenD、沪深腾讯 | 美港 OpenD、沪深东方财富 | 同上 |

OpenD 用户可选下列命令。把 `--with` 及其值放在 `--from` 之前，本机先登录 OpenD。分时查询使用短连接订阅常规时段分钟数据，受订阅额度与最短持有期限制。SDK 在子进程中运行，连接关闭后由 OpenD 回收。未调用历史额度购买、交易或账户接口。

```sh
uvx --python 3.12 --with futu-api==10.6.6608 --from git+https://github.com/JimmyWangJimmy/tickerlight.git@main tickerlight-mcp --mode mixed
```

所有非演示模式的日周线单独查腾讯，新闻与公告查富途公开搜索，宏观查东方财富。研究默认查询相关标题，可用 `include_news:false` 跳过。主动选择 events 或 finance 任务会请求相应数据。**纯 OpenD 模式约束的是报价、分时和财务**。要求完全不访问公开渠道时请勿请求日周线、宏观、事件，在研究请求中关闭新闻。

## 工具清单

工具参数可从 `tools/list` 直接发现。股票代码推荐 US.QQQ、HK.00700、SH.600519、SZ.300750。美股支持 1–5 个英文字母，港股五位数字，沪深六位数字。内置少量别名，语法匹配不代表真实上市。名称歧义应追问用户。

| Tool | 示例参数 | 结果 |
| --- | --- | --- |
| coverage | `{}` | 当前路由及能力边界，不做联网探活 |
| resolve_symbol | `{"code":"阿里"}` | 多地上市候选，ambiguous 时先询问 |
| market_snapshot | `{"code":"HK.00700"}` | 币种、价格、昨收、涨跌百分比、交易状态、时间和资格 |
| price_history | `{"code":"QQQ","period":"minute","limit":30}` | minute、day 或 week，2–120 条上限，按 columns 画图，单位见 unit |
| quarterly_metrics | `{"code":"AAPL"}` | 至多四期，具体口径见下 |
| company_events | `{"code":"SH.600519","kind":"notice"}` | news 近 24 小时或 notice 近 180 天内，至多五条相关标题、时间和原文链接 |
| macro_series | `{"indicator":"us_yield_curve"}` | cn_cpi 全国 CPI 同比与环比，或美债 2、5、10、30 年收益率，单位 % |
| research_brief | `{"code":"QQQ","benchmark":"SPY","include_financials":false}` | 固定证据、反证、后续检查和 snapshot_id |
| compare_performance | `{"code":"NVDA","benchmark":"AAPL"}` | 共同连续 5–30 分钟回报率和差值，单位分别为 %、百分点 |
| follow_up | `{"snapshot_id":"…","task":"challenge"}` | 从同一快照改换角度，不请求新数据 |
| verify_research | `{"snapshot_id":"…"}` | 核对输入摘要并复算已生成的研究报告 |

旧版两个同名工具仍接受 code 参数。新版本返回统一封装，调用方应读取 data 而非依赖旧返回文本。原来依赖富途单季指标时需配置 opend。研究 task 可选 brief、challenge、relative、flow、events、finance、verify。最后一个给出下一步验证条件，复算工具另用 verify_research。未请求的财报或新闻不会在追问时自动加入原快照。需要新信息请重新研究。

## 证据与边界

- version 为协议版本。asof 为信息截止或获取时间，UTC 秒。event_at 为报价时间，fetched_at 为接收时间，新闻 ts 为发布时间。历史与报告使用原始日期。不要把观察期、接收时刻当成披露时刻。时间差可能来自交易稀疏、休市或时钟偏差。
- status 可能是 ok、partial、unavailable、ambiguous、refused 或 error。无效参数也可能返回 MCP isError。即使成功也应检查 state、eligible、warnings 和缺失字段。公开行情不保证实时。港股常有延迟，仅供带时间回看。盘中落后超过 120 秒即停止短线推断。休市和午休只可复盘。交易日历并不覆盖所有假日、临时停牌和早收市。
- 分钟是原始同源价格，源成交量单位可能不同。缺口不插值，不跨午休算五分钟，不混用复权序列。OpenD 美股跨午夜时，上一常规交易日只作为独立历史图，不能和新日期报价计算强弱。日线复权口径见 adjustment，周线取至多 250 个交易日聚合，首尾可能不完整，limit 不保证有足够数据。对照必须同市场同状态，不能把任意股票称为大盘。详见[计算公式](research.md)。
- 公开美股筛选单季，港股及 A 股保留原始累计期间，绝不直接当成单季。以 basis、start、end、currency 为准，收益和归母利润以报告货币计，每股指标按每股计。OpenD 保留单季字段和原始比例尺度，margin_raw、cash_raw 遵循供应商定义。基金或无覆盖标的可为空。宏观月份和[美债交易日](https://data.eastmoney.com/cjsj/zmgzsyl.html)不是发布时间，不可回测历史可知性。
- 新闻来自富途公开搜索，公告是按标题筛选的聚合结果，非交易所全量披露。标题匹配会漏报或误报，不能证明因果。未接入完整 SEC 披露库、衍生品、分析师一致预期、供应链、持仓或长期记忆。
- 本机一个进程对应一个客户端，串行调用，并发繁忙会拒绝。报价缓存 12 秒，分时 25 或 60 秒，事件 180 秒，日周线 300 秒，财报 900 秒，宏观 1800 秒。最多 64 个缓存项、32 个研究快照，快照最长 10 分钟可用，进程退出即丢弃。调用等待上限 26 秒，后台读操作可能仍在收尾。公开 HTTP 仅指定 HTTPS 目的地，无重定向，超时或网关错误至多重试一次。新闻有两秒间隔及 429 退避。复算只验证与冻结输入一致，无法鉴别供应商真伪。
- 开源许可只覆盖[项目代码](../LICENSE)。不打包第三方行情、新闻、模型或富途 SDK。用户需遵守各数据源的访问和再分发条款。按需向固定提供方发送公开代码、目录公司名或指标，不读取终端配置、自选、私有文件或账户。第三方 MCP 客户端或模型服务可能另行存储工具参数及结果。默认只提供 stdio，禁止将同一进程共享给互不信任的用户。

## 开发与验收

在干净 Python 3.12 环境使用[锁定版本](../requirements-mcp.lock)与[官方 SDK](https://github.com/modelcontextprotocol/python-sdk)。核心数据入口在 [mcp_feeds](../tickerlight/mcp_feeds.py)，业务编排在 [mcp_backend](../tickerlight/mcp_backend.py)，工具注册在 [mcp_server](../tickerlight/mcp_server.py)。接入新源应校验标的、时区、单位、可知时间、权限与失效场景，禁止将标题或工具参数当作命令。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -c requirements-mcp.lock .
.venv/bin/python -m unittest discover -s tests -p test_mcp.py -v
.venv/bin/tickerlight-mcp --mode demo --check
```

[示例客户端](../examples/mcp_client.py)读取随附 JSON，通过 uvx 拉起 GitHub 版本。运行 `.venv/bin/python examples/mcp_client.py`，或加 `--demo`。CI 使用已安装包和两个独立子进程，检查初始化、工具发现、所有输入输出模式、合成报价、比较、追问、篡改、进程隔离与拒答。CI 不依赖行情权限，不评价模型能力。实盘可复查美股 QQQ、港股 00700、沪市 600519、深市 300750。外部接口可变，实测只能证明当次可用。

在公开仓库的 main 分支，CI 还会在没有检出工作区的 Linux 运行器中，通过 uvx 从当前提交的公开 Git URL 安装，执行离线 MCP 往返。它验证分发路径，不向行情方发请求。
