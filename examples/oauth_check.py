"""Exercise the built Worker on loopback with a disposable demo identity."""

import asyncio
import base64
import hashlib
import json
import re
import secrets
from urllib.parse import parse_qs, urlsplit

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

BASE = "http://127.0.0.1:8899"
RESOURCE = BASE + "/api/mcp"
CALLBACK = "http://127.0.0.1:5600/callback"
CASES = [
    (
        "compare_markets",
        {"metric": "reported_exports", "markets": ["CN", "US", "KR", "TW", "JP", "HK"]},
    ),
    ("compare_markets", {"metric": "tw_sales", "markets": ["2330", "2454"]}),
    ("compare_markets", {"metric": "corn_stocks", "markets": ["US", "CN"]}),
    ("compare_markets", {"metric": "price_oil", "markets": ["BRENT", "WTI", "DUBAI"]}),
    ("search", {"query": "2330"}),
    ("fetch", {"id": "tw_sales.2330"}),
    ("compare_markets", {"metric": "price_metals", "markets": ["COPPER", "ALUMINUM"]}),
    ("compare_markets", {"metric": "corn_use", "markets": ["US", "CN"]}),
]


async def login(http):
    verifier = secrets.token_urlsafe(54)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    registration = await http.post(
        BASE + "/oauth/register",
        json={"redirect_uris": [CALLBACK], "token_endpoint_auth_method": "none"},
    )
    cid = registration.json()["client_id"]
    state = secrets.token_urlsafe()
    params = {"client_id": cid, "resource": RESOURCE, "redirect_uri": CALLBACK}
    page = await http.get(
        BASE + "/oauth/authorize",
        params={
            **params,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "response_type": "code",
        },
    )
    nonce = re.search(r'name="nonce" value="(\w+)"', page.text)
    if not nonce:
        raise RuntimeError("Run the loopback demo with --demo-user")
    redirect = await http.post(
        BASE + "/oauth/approve",
        data={"decision": "allow", "nonce": nonce[1]},
        headers={"origin": BASE},
    )
    dest = urlsplit(redirect.headers["location"])
    q = parse_qs(dest.query)
    if (
        q["iss"] != [BASE]
        or q["state"] != [state]
        or dest.geturl().split("?")[0] != CALLBACK
    ):
        raise RuntimeError("OAuth redirect rejected")
    r = await http.post(
        BASE + "/oauth/token",
        data={
            **params,
            "code": q["code"][0],
            "code_verifier": verifier,
            "grant_type": "authorization_code",
        },
    )
    return r.json()["access_token"]


async def check():
    async with httpx2.AsyncClient(timeout=60, trust_env=False) as http:
        token = await login(http)
        http.headers.update({"Authorization": "Bearer " + token})
        try:
            for mode in ["2026-07-28", "legacy"]:
                async with Client(
                    streamable_http_client(RESOURCE, http_client=http),
                    mode=mode,
                    read_timeout_seconds=60,
                ) as client:
                    tools = (await client.list_tools()).tools
                    assert len(tools) == 26 and all(
                        t.annotations.read_only_hint for t in tools
                    )
                    print(
                        json.dumps(
                            {"protocol": client.protocol_version, "tools": len(tools)}
                        )
                    )
                    for tool, args in CASES:
                        item = await client.call_tool(tool, args)
                        assert not item.is_error
                        data = item.structured_content
                        if tool == "compare_markets":
                            replay = await client.call_tool(
                                "verify_research", {"snapshot_id": data["snapshot_id"]}
                            )
                            assert replay.structured_content["data"]["matched"]
                            d = data["data"]
                            j = d["periods"].index(d["latest_common"])
                            out = {
                                "as_of": d["latest_common"],
                                "unit": d["indicator"]["unit"],
                                "values": {
                                    k: vals[j] for k, vals in d["values"].items()
                                },
                                "delivery": d["delivery"],
                                "replay": True,
                            }
                        elif tool == "search":
                            out = {"id": data["results"][0]["id"]}
                            assert out["id"] == "tw_sales.2330"
                        else:
                            out = {"id": data["id"], "source": data["url"]}
                            assert data["text"]
                        print(
                            json.dumps(
                                {"tool": tool, "args": args, "result": out},
                                ensure_ascii=False,
                            ),
                            flush=True,
                        )
        finally:
            await http.post(
                BASE + "/oauth/disconnect",
                headers={"origin": BASE},
                data={"confirm": "yes"},
            )


if __name__ == "__main__":
    asyncio.run(check())
