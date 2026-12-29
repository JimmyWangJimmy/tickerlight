# TickerLight edge service

[Connect to the hosted server](../docs/remote.md) · [Client config](../examples/mcp-remote.json)

The edge runtime is a standalone JavaScript implementation of the JSON response path of MCP Streamable HTTP. It runs independently of the desktop, OpenD, and the Python reference server. It exposes a bearer-authenticated catalog on POST /api/mcp and the authenticated Site integration on POST /mcp. No arbitrary upstream URLs, brokerage credentials or trading operations. A fixed [Hong Kong first-registration table](../docs/signals.md) ships with the service. Data from the Hong Kong SAR Government and Transport Department via DATA.GOV.HK remain their intellectual property under the [data terms](https://data.gov.hk/en/terms-and-conditions). No subscription records are included.

From the repository root, with Node 22.22 or newer:

```sh
node edge/build.mjs
node --test edge/test.mjs
node edge/local.mjs serve --demo-user
```

The optional loopback test server uses Node SQLite and listens on 127.0.0.1:8899. The explicit demo flag injects a temporary loopback-only identity. Never expose this process to the network. Open the local page, issue a throwaway key and provide it via TICKERLIGHT_LOCAL_TEST_KEY. Do not use a production key. In a separate shell with the Python remote environment from [the guide](../docs/remote.md), run:

```sh
python examples/remote_client.py http://127.0.0.1:8899/api/mcp
```

To update the generated tool catalog run `python -m edge.catalog` in that same environment. CI checks the generated file against the Python contracts. The in-memory adapter and fixtures are only used by local tests.

The production build takes a destination file as an optional argument. Deploy the resulting ES module with a D1 binding named DB, all ordered SQL migrations in drizzle and the MCP capability enabled. The published service uses ChatGPT Sites. Its deployment identity and credentials are outside this repository. A GitHub push does not republish the Site. The edge runtime does not require the Render configuration.

The public website uses the platform sign-in to issue up to five personal keys with a 90-day expiry. Only digests of keys and user identifiers are stored. The Worker must run behind the Sites ingress which authenticates and sanitizes identity headers. Never trust direct client-supplied oai-* headers on other platforms. The API checks the key on every request including session termination. Snapshots are bound to the credential and, on legacy connections, to the session. The Python self-hosted reference server has separate access controls and must be protected independently. Never store credentials in tool inputs. Results are evidence at a point in time, not financial advice. Public feeds can be delayed or unavailable. Confirm provider permissions before running your own service or redistributing data.
