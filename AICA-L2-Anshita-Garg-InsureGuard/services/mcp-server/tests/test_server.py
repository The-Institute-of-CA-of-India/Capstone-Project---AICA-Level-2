"""The MCP protocol layer, through the SDK's in-process client."""

from __future__ import annotations

import asyncio
import json

from conftest import AS_OF
from mcp import Client

from insureguard_mcp.server import build_server
from insureguard_mcp.store import MemoryStore, StoreError

NAMES = {"get_expiring_policies", "get_claim_status", "premium_trend", "claims_summary", "analyse_policy_gap", "list_claims", "compare_premium_rates"}


def call(server, name, args):
    async def go():
        async with Client(server) as c:
            return await c.call_tool(name, args)

    return asyncio.run(go())


def server_for(tables):
    return build_server(store_factory=lambda: MemoryStore(tables), as_of=lambda: AS_OF)


def test_lists_seven_read_only_tools_with_schemas(tables):
    async def go():
        async with Client(server_for(tables)) as c:
            return (await c.list_tools()).tools

    tools = asyncio.run(go())
    assert {t.name for t in tools} == NAMES
    for t in tools:
        assert t.annotations.read_only_hint is True and t.annotations.destructive_hint is False
        assert t.description and t.input_schema["properties"]
        assert bool(t.input_schema.get("required")) == (t.name != "list_claims")  # every list_claims filter is optional
    days = next(t for t in tools if t.name == "get_expiring_policies").input_schema["properties"]["days"]
    assert days["minimum"] == 1 and days["maximum"] == 730


def test_tool_returns_structured_json(tables):
    r = call(server_for(tables), "get_expiring_policies", {"days": 30})
    assert not r.is_error and r.structured_content["count"] == 8
    assert json.loads(r.content[0].text)["count"] == 8


def test_not_found_is_a_normal_result(tables):
    r = call(server_for(tables), "get_claim_status", {"claim_no": "CLM/1999-00/XX/001"})
    assert not r.is_error and r.structured_content["found"] is False


def test_invalid_arguments_are_tool_errors(tables):
    s = server_for(tables)
    r = call(s, "get_expiring_policies", {"days": 0})
    assert r.is_error
    r = call(s, "claims_summary", {"from_fy": "FY2025-26", "to_fy": "FY2024-25"})
    assert r.is_error and "Put the earlier year first" in r.content[0].text


def test_database_failure_is_reported_cleanly():
    def broken():
        raise StoreError("Supabase is not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the repo-root .env.")

    r = call(build_server(store_factory=broken, as_of=lambda: AS_OF), "premium_trend", {"policy_class": "Motor", "years": 3})
    assert r.is_error and "Supabase is not configured" in r.content[0].text


def test_store_is_read_only():
    from insureguard_mcp import store

    assert not any(hasattr(store.SupabaseStore, m) for m in ("insert", "update", "delete", "upsert"))
    assert "select(\"*\")" in open(store.__file__, encoding="utf-8").read()


def test_list_claims_over_the_protocol(tables):
    r = call(server_for(tables), "list_claims", {"status": "open", "limit": 3})
    assert not r.is_error and len(r.structured_content["claims"]) == 3 and r.structured_content["matching"] == 10
    r = call(server_for(tables), "list_claims", {"status": "pending"})
    assert r.is_error
    r = call(server_for(tables), "compare_premium_rates", {"years": 3})
    assert not r.is_error and r.structured_content["classes"][0]["class"] == "Group Health"
