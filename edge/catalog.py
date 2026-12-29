"""Run python -m edge.catalog in the remote environment to refresh wire schemas."""

import json
from pathlib import Path

from edge.signals import EXTRA
from tickerlight.mcp_contract import Result
from tickerlight.mcp_tools import TOOLS

catalog = [
    {
        "name": name,
        "description": desc,
        "inputSchema": args.model_json_schema(),
        "outputSchema": Result[data].model_json_schema(),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "openWorldHint": name
            not in {
                "world_catalog",
                "coverage",
                "resolve_symbol",
                "verify_research",
                "follow_up",
                "research_schema",
                "hk_car_registrations",
            },
        },
    }
    for name, (args, data, desc) in (TOOLS | EXTRA).items()
]
Path(__file__).with_name("catalog.json").write_text(
    json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
