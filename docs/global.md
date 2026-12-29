# 全球产业对比

[打开工作台](https://tickerlight-mcp.jimmywang000.chatgpt.site/global) · [目录 JSON](https://tickerlight-mcp.jimmywang000.chatgpt.site/api/world) · [每日版本](https://github.com/JimmyWangJimmy/tickerlight/tree/global-data) · [运行记录](https://github.com/JimmyWangJimmy/tickerlight/actions/workflows/world.yml)

v2 共 145 条序列。起始版本有 36 个商品类别的双向贸易额、8 项电力和 12 项年度指标。市场列表取有观测值的国家和地区的并集。代码使用 ISO 3166-1 alpha-2，排除区域合计。一个序列有记录，不代表每期都披露。核对日与统计期分别返回。

## 新增 53 条序列

- `reported_exports`、`reported_imports`、`reported_balance` 为各地对世界的月度货物贸易美元值。源自 [OECD (2026), International merchandise trade statistics, OECD Data Explorer](https://data-explorer.oecd.org/vis?df%5Bag%5D=OECD.SDD.TPS&df%5Bid%5D=DSD_IMTS%40DF_IMTS)（起始版本取于 2026-12-29，后续见 checked）及[使用条款](https://www.oecd.org/en/about/terms-conditions.html)。使用 W、C、N、N 维度及原表倍率。台湾地区直接取当地月报。香港使用[香港政府统计处](https://www.censtatd.gov.hk/en/web_table.html?id=410-50001)月报和[香港金融管理局](https://apidocs.hkma.gov.hk/documentation/market-data-and-statistics/monthly-statistical-bulletin/er-ir/er-eeri-periodaverage/)月均汇率折算。香港特区政府及相关机构保留数据权利，见 [DATA.GOV.HK](https://data.gov.hk/en/terms-and-conditions)。仅对金额同时存在的月份计算差额。
- `tw_sales` 和 `tw_ytd` 使用[台湾证券交易所上市公司每月营业收入汇总表](https://data.gov.tw/dataset/18420)，依据[政府資料開放授權條款第 1 版](https://data.gov.tw/license)整理，单位千新台币。以股票代码查询，例 `["2330","2454"]`。首版仅当期、可用上月及上年同期，后续逐月留存。累计与单月不可混用。
- [美国普查局 M3](https://www.census.gov/manufacturing/m3/historical/timeseries.html) 经圣路易斯联储 FRED 发布的季调月度制造业[出货](https://fred.stlouisfed.org/series/A34SVS)、[新订单](https://fred.stlouisfed.org/series/A34SNO)、[未交付订单](https://fred.stlouisfed.org/series/A34SUO)和[库存](https://fred.stlouisfed.org/series/A34STI)，分别用 `us_shipments`、`us_new_orders`、`us_backlog` 和 `us_inventory`。行业代码 ELECTRONICS、MACHINERY、ELECTRICAL、TRANSPORT 对应 A34S、A33S、A35S、A36S 前缀，各序列后缀为 VS、NO、UO、TI。原始百万美元换算为美元。计算机与电子产品新订单不含半导体订单。所有这些序列是行业汇总。
- [USDA FAS PSD](https://apps.fas.usda.gov/psdonline/app/index.html#/app/downloads) 提供八种农产品的市场年度产量、国内消费、进出口与期末库存。例 `corn_use`、`soy_stocks`。含预测与历史修订，年度起点因经济体和品种而异。仅映射可核对名称的经济体。库存是存量。
- [世界银行 Pink Sheet](https://www.worldbank.org/en/research/commodity-markets) 月度名义美元价格按单位分组。例 `price_oil` 选 `BRENT`、`WTI` 和 `DUBAI`。还可选择 `price_metals`、`price_gas`、`price_grain`。不同交货地与品质应单独解释。
- `search` 可通过指标或公司代码定位条目，`fetch` 读取来源和样本，`world_catalog` 列出全部序列。调用 `compare_markets` 时，markets 对企业指股票代码，对基准价指该篮子的代码，对美国制造业指行业代码，其余使用 ISO 两位代码。网页图表将千吨与千新台币换算为吨与新台币，导出和 MCP 保留原单位。GitHub 上的开放数据快照可独立读取。登录要求适用于托管查询。

## 同口径比较

- [集成电路](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs8542_in.CN.US.KR.TW.JP.HK)、[存储器](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs854232_in.CN.US.KR.TW.JP.HK)和[制造设备](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs848620_out.CN.US.KR.TW.JP.HK)均为月度欧元金额。按欧盟申报方向，`_in` 表示从伙伴进口，`_out` 表示向伙伴出口。含欧盟内部贸易，伙伴归属口径可能不同。不能推断各地全球出口、物理出货量、生产能力或企业市场份额。HS 子项可能属于同一父项，不得相加。日本实际出货量见[港日月表](industry.md)。
- [港口吞吐量](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#ports.CN.US.KR.TW.JP.HK)使用年度标准箱。年度货物进出口覆盖各地面向全球的贸易，按当年美元计价。台湾地区使用当地官方月表补充，只汇总完整日历年，范围和修订进度可能不同。
- [电力需求](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#demand.CN.US.KR.TW.JP)与发电分项按月展示，单位为 TWh。香港本地终端用电另列。宏观、研发等年度序列在部分地区缺报。
- 选取前六按截止期有值的市场排序。同比使用上年同期的正基数，百分比序列返回百分点差。基期指数从窗口内各地均为正值的首期开始。空值不插补。比较同一时期请点击「最新共同期」，没有共同期时应缩小市场集合或调整时间范围。

## MCP

完成[托管服务](remote.md)的 OAuth 授权，先调用 `world_catalog` 获取指标、单位、频率、方向与市场代码。再调用 `compare_markets`，支持 1–12 个不同市场，1–36 期，截止日期可省略。月度格式为 YYYY-MM，年度为 YYYY。默认比较六地最近 12 期的集成电路进口额。

```json
{"name":"compare_markets","arguments":{"metric":"hs854232_in","markets":["CN","US","KR","TW","JP","HK"],"periods":24}}
```

`periods`、`values`、`change` 按下标对应。检查 `latest_common`、`missing_markets`、`checked` 和 `delivery`。调用 `verify_research` 可在 10 分钟内复算查询快照。基期指数由网页计算，导出文件和 MCP 都保留原值与同比。登录后的 [JSON 分表](https://tickerlight-mcp.jimmywang000.chatgpt.site/api/world/hs8542_in)供图表使用，需登录。鉴权 MCP 单独提供定制查询和快照。

## 来源与许可

- [Eurostat Comext DS-045409](https://ec.europa.eu/eurostat/databrowser/view/ds-045409/default/table?lang=en) · [再利用规则](https://ec.europa.eu/eurostat/help/copyright-notice)。申报方固定为 EU27_2020，使用 VALUE_IN_EUROS。TickerLight 翻译、筛选和计算，Eurostat 不对处理结果负责。
- [Ember Monthly Electricity Data](https://ember-energy.org/data/monthly-electricity-data/) 和 [World Bank World Development Indicators](https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators) 按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。具体指标页列出原始机构和定义。保留源机构的署名和适用条款。
- 台湾地区[国际商港货柜装卸量](https://data.gov.tw/dataset/8368)取国际商港总计，[进出口贸易值](https://data.gov.tw/dataset/8378)将百万美元转为美元。按[政府資料開放授權條款第 1 版](https://data.gov.tw/license)标注。以上数据由 TickerLight 整理，数据许可与代码许可独立。

## 更新与重建

[采集任务](../.github/workflows/world.yml)每日 04:43 UTC 触发。来源校验失败时保留该指标的前次版本并告警。网站按访问刷新，正常缓存一小时，下载失败后五分钟再试，保留缓存或回退到随附版本。公开采集只使用预设地址，客户端不能提供抓取地址。新增指标或扩展市场代码表需重新构建网站。

在仓库根目录，以 Python 3.12 和 Node 22 运行以下命令。可将上次发布的各分表置于 previous/，初次运行应核对 report/status.json 为空数组后再生成随附快照。

```sh
python -m pip install pycountry==24.6.1 openpyxl==3.1.5
python -m unittest discover -s world
python world/sources.py
node edge/snapshot.mjs report
node edge/build.mjs
node --test edge/test.mjs
```
