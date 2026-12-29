# TickerLight · Remote MCP

## 直接接入 · Connect

```text
https://tickerlight-mcp.jimmywang000.chatgpt.site/api/mcp
```

Choose **Streamable HTTP**, paste the complete URL and select **No authentication**. No server, login or API key required. The [JSON configuration](../examples/mcp-remote.json) is ready to use. The endpoint expects MCP POST requests. A browser GET may return 405. The [health endpoint](https://tickerlight-mcp.jimmywang000.chatgpt.site/healthz) checks service availability only.

添加自定义远程 MCP，选择 Streamable HTTP，粘贴完整地址，认证选「无」。请保留 `/api/mcp`。独立的 `/mcp` 路径由托管平台管理，需要登录。服务无需本机 OpenD、网页或掌机。也可以继续用[本地版](mcp.md)。

试问「比较 QQQ 与 SPY 最后一个共同交易窗口，找出反证，展示最近 30 个观测分钟，并基于同一份快照复算。」先检查 mode、status、warnings 和时区。未授权、延迟、休市和空数据必须明确区分。没有可比窗口时应拒绝推断。

## 云端实现与边界

- [云端版源码](../edge/)使用 JavaScript Worker 运行 Streamable HTTP，与 Python 版共用 11 个工具的输入和输出结构。支持 2026-07-28 的发现请求和 2025-11-25 的初始化与会话。用官方 Python 客户端验证。两套实现的研究文案和细节可能不同。
- 只读查询美股、港股与沪深 A 股。公开来源包括腾讯财经、东方财富和富途新闻搜索。日线和周线在主源不可用时会尝试 Yahoo Finance，按整段序列切换。请核对 source 和 adjustment，勿混用复权口径。云端不访问本机或账户。数据可能延迟，检索结果可能不完整。检查 `state`、`event_at`、`source` 和 `warnings`。交易时段按常规时钟估计，未纳入完整节假日和提前收市日历。没有数据时不会用模拟价格补齐。标题来自第三方，应回到原文核实。
- 相对收益按最近连续 5 至 30 分钟的共同窗口计算，交易中断与缺失不插值。历史日线最多取 250 个交易日再聚合周线。研究只提供证据和反证提示，不做预测或交易。
- 不要传入账户或隐私信息。云端只在数据库保存临时会话标记和研究证据。快照最多可读 10 分钟，旧版会话 30 分钟，容量淘汰可能提前失效。过期行在后续写入时清理。旧版快照与会话绑定。新版匿名访问依赖随机的 `snapshot_id`，持有者可在有效期内复查该次研究，请勿公开。平台可能保留访问元数据。
- 每次请求上限 16 KiB。每个运行实例每分钟最多 360 个请求，其中需要访问外部数据的工具调用最多 72 次。限额可能由多个用户共享。服务不承诺行情实时性或持续可用性。开源许可只涵盖代码。
- [服务源码与本地测试](../edge/README.md) · [官方客户端验收脚本](../examples/remote_client.py)。

## 可选的 Python 自托管版

以下限制和配置仅适用于 Python 服务。使用上面的公共地址时可以跳过本节。

- 同一条 `/mcp` 路由使用[官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk) 2.3.0。按 [2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports) 支持 server/discover 和逐请求版本元数据，也支持 [2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) 的 initialize、通知、Mcp-Session-Id 和 DELETE。传输由 SDK 校验和处理。GET /healthz 只返回进程存活状态。
- [11 个工具及输出结构](mcp.md#工具清单)与本地版共享。远程进程固定为 public，不能选择本机网关、账户、私有文件或任意 URL。不会读取自选、交易或下单。没有模拟回退。按需访问腾讯财经行情和历史、东方财富财务及宏观、富途公开新闻与公告搜索。搜索标题只是线索，不作因果证明。数据可能延迟、受区域和频率限制或变更。代码的 MIT 许可不授予行情再分发权，托管方须先确认公开服务的使用许可。
- 同一份研究返回随机 snapshot_id。请把它当作临时访问凭据，不要转发。验证结果中的 digest 是内容摘要，不能替代 snapshot_id。旧版必须同时持有创建会话。新版协议没有传输会话，客户端回传服务端签发的 HttpOnly Cookie 时会额外绑定该 Cookie。无 Cookie 的匿名客户端依赖不可猜测的随机句柄，泄漏句柄可能授权他人读取该次公开研究。没有账户身份保证。不要上传私人记录。
- 单进程内存保存最多 48 份研究，最长 10 分钟，容量淘汰、重启或休眠会提前失效。不同请求不共享助手状态，只短时复用公开行情缓存。最多 64 个旧版会话。请勿启用多 worker 或水平扩容，除非先实现有隔离的共享存储。
- 限制单次请求 16 KiB、单份结构化结果 48 KB、等待 26 秒、并发研究 4 个、每分钟全局 360 次请求、每个直连地址 120 次、上游操作 72 批。代理后客户端可能共享限额。超时后底层读取可能仍在收尾。只接受精确 Host 和缺省或同源 Origin，拒绝请求压缩与 URL 参数。关闭应用访问日志，云平台仍可能保留连接元数据。这个匿名入口适合公开、非敏感、低频查询。没有管理接口。不要直接公开 OpenD 或 8781。

## 维护者部署

优先使用仓库根目录 [render.yaml](../render.yaml) 创建单实例免费 Web 服务。已有权限的维护者可以打开 [Render Blueprint](https://dashboard.render.com/blueprint/new?repo=https://github.com/JimmyWangJimmy/tickerlight)，核实工作区、免费额度及外部数据许可。不要选择付费资源。服务读取平台注入的 RENDER_EXTERNAL_HOSTNAME 和 PORT。自动部署默认关闭。以平台实际分配域名为准，追加 /mcp。按[免费实例说明](https://render.com/docs/free)，空闲后可能休眠，首次访问会冷启动。不要用定时请求维持唤醒。

也可用单独的 Python 3.12 环境从仓库根目录启动。远程依赖与本地 stdio 的 SDK 主版本不同，请勿把两个环境混装。

```sh
python3.12 -m venv output/http
output/http/bin/python -m pip install -r requirements-remote.lock
output/http/bin/python -m unittest discover -s remote_tests -v
output/http/bin/python -m tickerlight.remote
```

默认只监听 127.0.0.1:8877。自行托管时，在可信 HTTPS 反向代理后设置 TICKERLIGHT_HOST 为准确的外部域名（不含协议、端口、路径）。设置该值会让服务监听所有接口，必须在网络层限制直连，只允许代理透传固定 Host。不要在个人电脑上把开发端口开放给公网。

在另一个终端执行以下命令，通过官方客户端分别验证两个协议版本。脚本使用公开标的，不发送凭据或保存行情。CI 仅使用合成上游和真实 TCP 做确定性测试。下方脚本验证云端的工具发现、行情可达性、追问和复算。省略地址则测试本机。若 QQQ 与 SPY 没有同时可用的分钟数据，校验会报错，不能把健康检查通过当成行情验证成功。

```sh
output/http/bin/python examples/remote_client.py https://tickerlight-mcp.jimmywang000.chatgpt.site/api/mcp
```
