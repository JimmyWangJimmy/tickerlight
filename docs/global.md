# 全球产业对比

[打开工作台](https://tickerlight-mcp.jimmywang000.chatgpt.site/global) · [目录 JSON](https://tickerlight-mcp.jimmywang000.chatgpt.site/api/world) · [每日版本](https://github.com/JimmyWangJimmy/tickerlight/tree/global-data) · [运行记录](https://github.com/JimmyWangJimmy/tickerlight/actions/workflows/world.yml)

起始版本有 36 个商品类别的双向贸易额、8 项电力和 12 项年度指标。市场列表取有观测值的国家和地区的并集。代码使用 ISO 3166-1 alpha-2，排除区域合计。一个序列有记录，不代表每期都披露。核对日与统计期分别返回。

## 同口径比较

- [集成电路](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs8542_in.CN.US.KR.TW.JP.HK)、[存储器](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs854232_in.CN.US.KR.TW.JP.HK)和[制造设备](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#hs848620_out.CN.US.KR.TW.JP.HK)均为月度欧元金额。按欧盟申报方向，`_in` 表示从伙伴进口，`_out` 表示向伙伴出口。含欧盟内部贸易，伙伴归属口径可能不同。不能推断各地全球出口、物理出货量、生产能力或企业市场份额。HS 子项可能属于同一父项，不得相加。日本实际出货量见[港日月表](industry.md)。
- [港口吞吐量](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#ports.CN.US.KR.TW.JP.HK)使用年度标准箱。年度货物进出口覆盖各地面向全球的贸易，按当年美元计价。台湾地区使用当地官方月表补充，只汇总完整日历年，范围和修订进度可能不同。
- [电力需求](https://tickerlight-mcp.jimmywang000.chatgpt.site/global#demand.CN.US.KR.TW.JP)与发电分项按月展示，单位为 TWh。香港本地终端用电另列。宏观、研发等年度序列在部分地区缺报。
- 选取前六按截止期有值的市场排序。同比使用上年同期的正基数，百分比序列返回百分点差。基期指数从窗口内各地均为正值的首期开始。空值不插补。比较同一时期请点击「最新共同期」，没有共同期时应缩小市场集合或调整时间范围。

## MCP

使用[托管服务](remote.md)已有密钥，先调用 `world_catalog` 获取指标、单位、频率、方向与市场代码。再调用 `compare_markets`，支持 1–12 个不同市场，1–36 期，截止日期可省略。月度格式为 YYYY-MM，年度为 YYYY。默认比较六地最近 12 期的集成电路进口额。

```json
{"name":"compare_markets","arguments":{"metric":"hs854232_in","markets":["CN","US","KR","TW","JP","HK"],"periods":24}}
```

`periods`、`values`、`change` 按下标对应。检查 `latest_common`、`missing_markets`、`checked` 和 `delivery`。调用 `verify_research` 可在 10 分钟内复算查询快照。基期指数由网页计算，导出文件和 MCP 都保留原值与同比。公开的 [JSON 分表](https://tickerlight-mcp.jimmywang000.chatgpt.site/api/world/hs8542_in)供图表使用，无需用户账户。鉴权 MCP 单独提供定制查询和快照。

## 来源与许可

- [Eurostat Comext DS-045409](https://ec.europa.eu/eurostat/databrowser/view/ds-045409/default/table?lang=en) · [再利用规则](https://ec.europa.eu/eurostat/help/copyright-notice)。申报方固定为 EU27_2020，使用 VALUE_IN_EUROS。TickerLight 翻译、筛选和计算，Eurostat 不对处理结果负责。
- [Ember Monthly Electricity Data](https://ember-energy.org/data/monthly-electricity-data/) 和 [World Bank World Development Indicators](https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators) 按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 标注。具体指标页列出原始机构和定义。保留源机构的署名和适用条款。
- 台湾地区[国际商港货柜装卸量](https://data.gov.tw/dataset/8368)取国际商港总计，[进出口贸易值](https://data.gov.tw/dataset/8378)将百万美元转为美元。按[政府資料開放授權條款第 1 版](https://data.gov.tw/license)标注。以上数据由 TickerLight 整理，数据许可与代码许可独立。

## 更新与重建

[采集任务](../.github/workflows/world.yml)每日 04:43 UTC 触发。来源校验失败时保留该指标的前次版本并告警。网站按访问刷新，正常缓存一小时，下载失败后五分钟再试，保留缓存或回退到随附版本。公开采集只使用预设地址，客户端不能提供抓取地址。新增指标或扩展市场代码表需重新构建网站。

在仓库根目录，以 Python 3.12 和 Node 22 运行以下命令。可将上次发布的各分表置于 previous/，初次运行应核对 report/status.json 为空数组后再生成随附快照。

```sh
python -m pip install pycountry==24.6.1
python -m unittest discover -s world
python world/sources.py
node edge/snapshot.mjs report
node edge/build.mjs
node --test edge/test.mjs
```
