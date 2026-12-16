"""Runs the command the reader will use, uvx --from <path> private-synthetic-data, over stdio like an agent does."""

import json
import os
from pathlib import Path

from mcp import Client, StdioServerParameters

PROJECT = Path(__file__).resolve().parent.parent


async def test_uvx_command_starts_and_serves_tools(fake_ollama):
    params = StdioServerParameters(
        command="uvx",
        args=["--from", str(PROJECT), "private-synthetic-data"],
        env={**os.environ, "PRIVATE_SYNTH_ROOT": str(fake_ollama.root)},
    )
    async with Client(params) as client:
        names = sorted(tool.name for tool in (await client.list_tools()).tools)
        assert names == ["audit_synthetic", "describe_seeds", "generate_synthetic"]
        result = await client.call_tool("describe_seeds", {"seeds_path": "seeds.csv"})
    assert json.loads(result.content[0].text)["rows"] == 6
