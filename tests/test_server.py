"""MCP server tests: tools are registered and callable through an in-process MCP client."""

import json

import anyio
import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from gita_search.server import mcp  # noqa: E402

TOOLS = {"get_verse", "get_range", "keyword_search", "semantic_search", "hybrid_search"}


def _call(name, args):
    async def go():
        async with Client(mcp) as client:
            return await client.call_tool(name, args)

    return anyio.run(go)


def _payload(result):
    if result.structured_content is not None:
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    return json.loads(result.content[0].text)


def test_tools_listed():
    async def go():
        async with Client(mcp) as client:
            return await client.list_tools()

    listed = {t.name for t in anyio.run(go).tools}
    assert TOOLS <= listed


def test_get_verse_over_mcp():
    res = _call("get_verse", {"id": "2.47"})
    assert not res.is_error
    assert _payload(res)["id"] == "2.47"


def test_invalid_id_over_mcp_is_tool_error():
    res = _call("get_verse", {"id": "2.73"})
    assert res.is_error
    assert "does not exist" in res.content[0].text


def test_keyword_search_speaker_filter_over_mcp():
    res = _call("keyword_search", {"query": "kinsmen", "speaker": "Arjuna", "limit": 5})
    assert not res.is_error
    items = _payload(res)
    assert items and all(i["verse"]["speaker"] == "Arjuna" for i in items)


def test_get_range_over_mcp():
    res = _call("get_range", {"chapter": 2, "start": 46, "end": 48})
    assert [v["id"] for v in _payload(res)] == ["2.46", "2.47", "2.48"]
