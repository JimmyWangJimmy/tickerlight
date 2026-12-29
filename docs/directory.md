# TickerLight ChatGPT directory package

The [source package](../plugin) contains a remote MCP integration for ChatGPT. It relies on the production OAuth service, not a local server. Deployment is separate from directory approval. The [published website](https://tickerlight-mcp.jimmywang000.chatgpt.site/) is available independently.

To build the upload from the repository root:

```sh
mkdir -p output
(cd plugin && zip -X ../output/tickerlight.zip plugin.json mcp.json assets/icon.png assets/logo.png)
unzip -t output/tickerlight.zip
```

The package follows the [OpenAI submission guide](https://developers.openai.com/plugins/deploy/submission). Use the OpenAI remote server extension in mcp.json for dynamic client registration. The generic Agent Plugins 1.0.0 validator may reject the OpenAI auth extension as an additional property. Removing the extension would omit required authentication information. Check the actual portal validation before submission.

The [walkthrough](agent-demo.mp4) replays real responses captured from the [SDK smoke test](../examples/oauth_check.py) with a disposable loopback identity and bundled statistical snapshots. It is separate from any ChatGPT host review. Reviewers should use an isolated sign-in, check both latest and common dates, and verify the API only reads public sources. Test credentials and verification tokens must stay outside the public repository. Do not upload a real person's account credentials.

Before submitting, check the verified publisher identity and organization, support URL, data rights, callback configuration and the exact domain challenge on the [Plugins dashboard](https://platform.openai.com/plugins). Confirm the seller identity and the current policy declarations there. Only publish after approval.
