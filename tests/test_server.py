"""MCP server tests: tools are registered and callable through an in-process MCP client."""

import json

import anyio
import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from gita_search.server import mcp  # noqa: E402

TOOLS = {"get_verse", "get_range", "keyword_search", "semantic_search", "hybrid_search", "report_data_issue"}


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


def test_report_data_issue_over_mcp(tmp_path, monkeypatch):
    path = tmp_path / "issues.jsonl"
    monkeypatch.setenv("GITA_ISSUES_PATH", str(path))
    res = _call("report_data_issue", {"verse_id": "18.66", "field": "transliteration",
                                      "description": "one word looks misspelt"})
    assert not res.is_error and _payload(res)["logged"] is True
    rec = json.loads(path.read_text().splitlines()[-1])
    assert rec["verse_id"] == "18.66" and rec["field"] == "transliteration" and rec["status"] == "open"
    assert rec["stored_value"]  # the stored text at report time, for the maintainer


def test_report_data_issue_rejects_bad_input(tmp_path, monkeypatch):
    monkeypatch.setenv("GITA_ISSUES_PATH", str(tmp_path / "issues.jsonl"))
    assert _call("report_data_issue", {"verse_id": "2.73", "field": "translation", "description": "x"}).is_error
    assert _call("report_data_issue", {"verse_id": "2.47", "field": "colour", "description": "x"}).is_error
    assert _call("report_data_issue", {"verse_id": "2.47", "field": "translation", "description": " "}).is_error
    assert not (tmp_path / "issues.jsonl").exists()
