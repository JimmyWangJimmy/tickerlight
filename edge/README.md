# TickerLight edge service

[Connect to the hosted server](../docs/remote.md) · [Client config](../examples/mcp-remote.json)

The edge runtime is a standalone JavaScript implementation of the JSON response path of MCP Streamable HTTP. It runs independently of the desktop, OpenD, and the Python reference server. It exposes a bearer-authenticated catalog on POST /api/mcp and the authenticated Site integration on POST /mcp. No arbitrary upstream URLs, brokerage credentials or trading operations. A fixed [Hong Kong first-registration table](../docs/signals.md) ships with the service. Data from the Hong Kong SAR Government and Transport Department via DATA.GOV.HK remain their intellectual property under the [data terms](https://data.gov.hk/en/terms-and-conditions). No subscription records are included.

From the repository root, with Node 22.22 or newer:

```sh
node edge/build.mjs
node --test edge/test.mjs
node edge/local.mjs serve --demo-user
```

The optional loopback test server uses Node SQLite and listens on 127.0.0.1:8899. The explicit demo flag injects a temporary loopback-only identity. Never expose this process to the network. Start the loopback demo, then run `python examples/oauth_check.py` from the repository root in the remote environment. This exercises registration, consent, PKCE and the two supported MCP protocol versions. No personal tokens are needed.

To update the generated tool catalog run `python -m edge.catalog` in that same environment. CI checks the generated file against the Python contracts. The in-memory adapter and fixtures are only used by local tests.

The production build takes a destination file as an optional argument. Deploy the resulting ES module with a D1 binding named DB, all ordered SQL migrations in drizzle and the MCP capability enabled. The published service uses ChatGPT Sites. Its deployment identity and credentials are outside this repository. A GitHub push does not republish the Site. The edge runtime does not require the Render configuration.

The ChatGPT Sites ingress authenticates site visitors and the native /mcp endpoint. Never trust oai-* headers without that boundary. External /api/mcp uses OAuth authorization code with PKCE, scoped tokens and dynamic public clients. No static API keys. Access tokens last one hour, rotating refresh tokens last 30 days, and /oauth/account can revoke all delegated grants. Read the [privacy page](privacy.html) for retention and processing. The open repository and normalized public statistical releases are independent of access to hosted queries.
