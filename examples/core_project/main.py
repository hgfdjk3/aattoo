from __future__ import annotations

import asyncio
import sys

from atom_core import AtomCore


async def main() -> None:
    provider_url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    core = AtomCore([
        {
            "name": "drive",
            "provider_url": provider_url,
            "metadata": {"environment": "local-example"},
        }
    ])

    manifest = await core.manifest("drive")
    print("Agent:", manifest["name"])
    print("Agent:", manifest["tools"])
    print("Source types:", [source_type["id"] for source_type in manifest["source_types"]])

    sources = await core.sources("drive", user_id="user_123")
    print("Root sources:", [source["name"] for source in sources])

    children = await core.sub_sources("drive", user_id="user_123", source_id=sources[0]["id"])
    print("Child sources:", [source["name"] for source in children])

    content = await core.source_content("drive", user_id="user_123", source_id=children[0]["id"])
    print("Content:", content["content"])

    results = await core.search("drive", user_id="user_123", query="search quality", source_type="drive")
    print("Search results:", [result["name"] for result in results])

    tool = await core.trigger_tool(
        "drive",
        user_id="user_123",
        tool="summarize",
        arguments={"source_id": children[0]["id"]},
    )
    print("Summary:", tool["result"]["summary"])


if __name__ == "__main__":
    asyncio.run(main())
