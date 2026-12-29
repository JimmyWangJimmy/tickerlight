# 因子与另类数据 · Hosted signals

[打开数据研究](https://tickerlight-mcp.jimmywang000.chatgpt.site/#lab) · [MCP 接入](remote.md) · [契约](../edge/signals.py) · [计算与来源](../edge/signals.js)

登录网站后，可在研究区直接运行查询。外部 Agent 通过 OAuth连接同一个托管服务。网站与 API 分别隔离快照。托管版有 26 个工具，本机 stdio 和 Python HTTP 参考实现保留 11 个。

用 `world_catalog` 查询[全球对比](global.md)指标和市场代码。

## 十一个可复算的工具

| 工具 | 参数示例 | 回答的问题 |
| --- | --- | --- |
| `compare_markets` | `{"metric":"hs854232_in","markets":["CN","US","KR","TW"]}` | 欧盟自各地进口的存储器金额如何变化？ |
| `factor_profile` | `{"code":"NVDA","benchmark":"QQQ"}` | 近期收益、风险、量能和相对基准的表现如何？ |
| `factor_screen` | `{"codes":["HK.00700","HK.09988","HK.01810"],"metric":"volatility_20d_pct"}` | 这组公司中谁的波动率最低？ |
| `attention_trend` | `{"code":"HK.00700"}` | 腾讯英文词条最近七天的浏览量相对前一周有何变化？ |
| `developer_activity` | `{"package":"typescript"}` | npm 下载量的变化持续了几天？ |
| `margin_activity` | `{"code":"SH.600519"}` | 最近五个披露日的融资净买入和余额变化是否一致？ |
| `hk_car_registrations` | `{"make":"BYD","fuel":"electric"}` | 香港电动私家车首次登记量和品牌份额同比变化多少？ |
| `hk_merchandise_trade` | `{"metric":"exports"}` | 香港出口额是否改善？ |
| `hk_container_throughput` | `{"metric":"total"}` | 香港港口集装箱吞吐量如何变化？ |
| `hk_electricity_consumption` | `{"metric":"industrial"}` | 工业用电同比与商业用电有何不同？ |
| `jp_semiconductor_shipments` | `{"metric":"memory"}` | 日本存储器出货由哪些分项构成？ |

[产业月表的更新规则和指标定义](industry.md)

各工具返回 `asof`（请求时刻，UTC 秒）、`data.through`（最近观测日期）、来源、原始请求链接、方法、质量提示和短期 `snapshot_id`。检查 `status`、`warnings` 及日期后再合并证据。复算时使用同一身份调用 `verify_research` 并传入该次的 `snapshot_id`。服务用冻结的输入重新计算并核对摘要，不访问外部数据。快照通常可读 10 分钟，可能因容量限制提前失效。复算一致只表明运算可重复，无法证明上游记录正确。新工具的快照只支持复算。原有 `follow_up` 使用研究简报快照。

## 香港私家车首次登记

[可视化与 JSON 下载](https://tickerlight-mcp.jimmywang000.chatgpt.site/auto)与 MCP 使用同一版本的[运输署月报表 4.1(e)](https://data.gov.hk/en-data/dataset/hk-td-tis_17-monthly-traffic-and-transport-digest-csv/resource/472658ca-1640-4fc2-be5c-eae62f9bf547)。资料由香港特别行政区政府运输署经 DATA.GOV.HK 提供。原始数据及其副本的知识产权归政府及有关机构所有，适用[开放数据使用条款](https://data.gov.hk/sc/terms-and-conditions)。项目 MIT 许可仅涵盖代码。TickerLight 负责汇总。数据与清华图书馆、CSMAR 和 RESSET 无关。

- 按 `YR_MTH` 和 `MAKE` 汇总 `FIRST_REG`，覆盖所有登记状态及车身类型。`fuel` 默认为 `electric`，仅计 `FUEL_TYPE_CODE=ELECTRIC`。选 `all` 可看所有燃料。`make` 接受运输署英文品牌或 `ALL`，不合并母公司名下其他品牌。
- 以 25 个月计算最近 13 个月的同比、环比及同类市场份额。份额同比单位为百分点。缺少品牌记录与登记量为零分开处理，基数为零不算增速。首次登记可晚于交付，不能据此反推销量或订单。
- 固定快照。用 `through` 核对统计月份，`asof` 为查询时间。不可作为历史时点已知数据。使用 `source_sha256` 标记该版源文件。更新时运行 [Prepare Hong Kong transport data](../.github/workflows/hk-cars.yml)，人工核对产物后更新 `edge/hk-cars.json`，再构建与测试。也可以下载官方英文 CSV 后运行 `python3 edge/hk_cars.py table.csv`。未设置自动发布。

## 收益与风险

剔除交易所当地当天的记录，避免用未完成的交易日。每组需要最近 61 个观测日期完全一致，禁止跨市场、重复标的和无声剔除。优先使用 Yahoo Finance 日线，失败或不对齐时整组尝试腾讯财经。拒绝混合来源、调整方式与日期。上游同时漏掉的交易日未必能检测到，超过五天的日历间隔会提示，超过十四天则放弃该序列。节假日也可能触发提示。

| metric | 方法 |
| --- | --- |
| `return_5d_pct`、`return_20d_pct`、`return_60d_pct` | 收盘价相对 5、20 或 60 个观测间隔前的简单收益率，单位 % |
| `volatility_20d_pct` | 最近 20 个简单收益率的样本标准差乘 √252，单位 % |
| `max_drawdown_60d_pct` | 61 个收盘价相对各自此前最高点的最小变动率，含当日，单位 % |
| `volume_ratio_5_20` | 近 5 个观测日均量除以更早的 20 个观测日均量，两个窗口不重叠 |
| `distance_sma20_pct` | 最新收盘价相对近 20 个收盘价算术均值的偏离，单位 % |

指定同市场基准后额外返回 60 期 β、皮尔逊相关系数和 20 期超额收益（百分点）。β 取标的与基准收益的协方差除以基准方差。分母为零时返回空值。排名仅在提交的 2–6 个标的内进行，默认按 20 日收益降序，波动率按升序。按输出精度并列排名，下一名跳号。无数值的项不排名。

这是描述性量价研究。注意 `adjustment`、拆股、除权和分红。不能将价格收益当成含分红总回报，也不能将当前样本当成历史时点可得的股票池。这些工具未做行业中性化、历史回测或交易成本模拟。

## 关注度、软件包和杠杆

- [Wikimedia Analytics](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/reference/page-views.html) 采用英文维基百科、全访问端、user 分类。仅查询[明确映射的公司词条](../edge/signals.js)。多地上市可能对应同一词条，不能将两份结果相加。浏览量受新闻事件、同名词条与语言覆盖影响，无法推断用户情绪或公司销售额。
- [npm 下载统计](https://github.com/npm/registry/blob/main/docs/download-counts.md) 通过非作用域包名查询。自动化构建、镜像和间接依赖会影响下载量，无法推断独立开发者人数或付费客户。不会自动归因到上市公司。
- 两种日频序列取 UTC 请求日前第 29 天至第 2 天，共 28 天。最近 7 天与紧邻的前 7 天比较。缺日保留为空，缺失窗口或基数为零时不给环比。
- [东方财富沪深两融](https://data.eastmoney.com/rzrq/stock/600519.html) 取最多 21 个已披露的历史日期，排除当地当天。融资净买入按融资买入额减偿还额计算，五期合计需要五条完整记录，余额变动率需要六条。金额单位为人民币元，融券卖出量单位为股。网页柱状图用万元展示净买入。两融数据只覆盖相关交易，不表示全部资金净流向。

## 建议的研究流程

先用 `factor_screen` 分别按收益和波动率排序，再用 `factor_profile` 选择有经济意义的基准。用 `attention_trend` 检查公司关注度，结合 `company_events` 回查公告原文。只有明确知道软件包与业务联系时再查 `developer_activity`。沪深标的可增加 `margin_activity`。逐一列出时间窗口、观察事实和其他解释，对每一份新证据单独复算。不同数据的发布日期和覆盖范围不同，不要将同期变化写成因果结论。
