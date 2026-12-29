# 产业数据

[交互图表](https://tickerlight-mcp.jimmywang000.chatgpt.site/industry) · [MCP 接入方法](remote.md) · [每日更新记录](https://github.com/JimmyWangJimmy/tickerlight/actions/workflows/industry.yml)

四个托管工具支持 `months`（1 至 24，默认 13）及可选的 `through`（截至月份，YYYY-MM）。下表首个指标为默认值。按自然月计算，未季调。每月数值保留单位、去年同期、同比、环比和原始分项。

| 只读工具 | metric 可选值 | 数据口径 |
|---|---|---|
| `hk_merchandise_trade` | exports / imports / total / balance | [香港统计处 410-50001](https://www.censtatd.gov.hk/en/web_table.html?id=410-50001) 的报关统计，百万港元。出口离岸价，进口到岸价。差额按金额变化比较，不计算百分比。 |
| `hk_container_throughput` | total / kwai_tsing / other | [香港运输及物流局](https://data.gov.hk/en-data/dataset/hk-tlb-tlb-mpb/resource/342f3752-d2d0-41f2-9083-c924f9915777) 公布的全港、葵青、其他码头千标箱，按公布的取整数值复算增速。 |
| `hk_electricity_consumption` | total / industrial / commercial / domestic / street | [香港统计处 915-91201](https://www.censtatd.gov.hk/en/web_table.html?id=915-91201) 本地用电，太焦耳除以 3.6 换算为吉瓦时，剔除燃气及外送电力。 |
| `jp_semiconductor_shipments` | mos / mcu / memory / linear | [日本经产省生产动态统计月报](https://www.e-stat.go.jp/stat-search/files?kikan=00550&layout=dataset&toukei=00550200&tstat=000001022932) 确报实数表 2360 的 1011、0124、0129、0119 项，按千个计算。销售数量 E 加其他出货数量 G。微控制器及存储器属于 MOS 子项，不要相加。linear 仅指标准线性电路。 |

例如让 Agent 先分别调用四项工具，取最早的 `latest_available`，再用同一个 `through` 和 `months=12` 比较。用 `verify_research` 传入对应 `snapshot_id` 可复算。地区和产业定义不同，不能据此推断因果。数据按最新修订值展示，历史月份查询不等同于历史时点已知的信息。

## 自动更新

[GitHub Actions](../.github/workflows/industry.yml) 每天 UTC 04:23 计划启动，也能手动运行。来源按月发布。任务核对单位、月份连续性、分项和总数。更新到独立的 `industry-data` 分支，不向代码分支回写。单源失败或月份回退时保留上次通过验证的序列，质量检查报错。网站和 MCP 在收到请求时复用同一个数据版本，正常缓存一小时，更新地址不可用则使用缓存或随版本发布的快照并在五分钟后可重试。浏览器打开的旧页面需要刷新。

`checked` 是官方来源最后成功核对的 UTC 时间，`latest_available` 是来源最新观测月，`through` 为本次结果的最后月份。`delivery` 区分 scheduled（定期发布）、retained（上游失败后沿用）、cached（缓存）与 bundled（随站快照）。检查 `warnings`，超过 72 小时未成功核对或最近观测月距今超过 120 天会提示。零基数和缺失月份不生成增长率。仪表盘使用登录后的汇总接口 `GET /api/industry`，远程 MCP 使用 OAuth。

香港资料由香港特别行政区政府统计处、运输及物流局通过 DATA.GOV.HK 提供，资料及副本的知识产权归政府和有关机构所有，适用[香港开放数据条款](https://data.gov.hk/sc/terms-and-conditions)。日本资料来自经产省及 [e-Stat](https://www.e-stat.go.jp/en/terms-of-use)。TickerLight 对原始数据进行了筛选、汇总及单位换算。代码的 MIT 许可不替代数据来源条款。
