"""Module 2 - MCP connection checklist, automated (CONN-xx)."""
import asyncio
import statistics
import time

import pytest

from banking_agent.mcp_hub import DEFAULT_SERVERS, MCPHub, server_params

pytestmark = pytest.mark.anyio  # run every async test on the anyio/asyncio runner

EXPECTED_TOOLS = {
    "core.list_accounts", "core.get_balance", "core.get_transactions", "core.list_beneficiaries", "core.transfer_funds",
    "cards.get_card_status", "cards.block_card", "cards.raise_dispute",
    "auth.send_otp", "auth.verify_otp", "auth.check_fraud",
}


async def test_conn01_handshake_all_servers(hub):
    assert hub.down == {}, f"servers failed to start: {hub.down}"
    for name, info in hub.server_info.items():
        assert info.protocolVersion, f"{name} returned no protocol version"
        assert info.capabilities.tools is not None, f"{name} does not advertise tools"
        assert info.serverInfo.name.startswith("securebank-")


async def test_conn02_tool_discovery_matches_contract(hub):
    assert set(hub.tools) == EXPECTED_TOOLS


async def test_conn03_every_tool_documented_with_schema(hub):
    for name, tool in hub.tools.items():
        assert tool.description and len(tool.description) > 20, f"{name}: weak description"
        assert tool.inputSchema["type"] == "object"
        for req in tool.inputSchema.get("required", []):
            assert req in tool.inputSchema["properties"], f"{name}: required '{req}' missing in properties"


async def test_conn04_resource_template_and_read(hub):
    core = hub.sessions["core"]
    templates = await core.list_resource_templates()
    assert any(t.uriTemplate == "bank://customers/{customer_id}/profile" for t in templates.resourceTemplates)
    res = await core.read_resource("bank://customers/C001/profile")
    assert "Priya Sharma" in res.contents[0].text
    assert "98XXXXX210" in res.contents[0].text  # phone stays masked


async def test_conn05_unknown_tool_is_rejected(hub):
    res = await hub.sessions["core"].call_tool("delete_all_accounts", {})
    assert res.isError


@pytest.mark.parametrize("args", [
    {"customer_id": "C001"},                                   # missing required account_id
    {"customer_id": "C001", "account_id": "ACC-1001", "limit": "ten"},  # wrong type
])
async def test_conn06_schema_validation_on_bad_arguments(hub, args):
    res = await hub.sessions["core"].call_tool("get_transactions", args)
    assert res.isError


async def test_conn07_one_server_down_does_not_kill_agent():
    servers = dict(DEFAULT_SERVERS, cards=server_params("banking_mcp.does_not_exist"))
    async with MCPHub(servers=servers) as h:
        assert "cards" in h.down and "core" not in h.down
        res = await h.call("cards.get_card_status", {}, customer_id="C001")
        assert res["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert (await h.call("core.get_balance", {"account_id": "ACC-1001"}, customer_id="C001"))["ok"]


async def test_conn08_latency_budget_p95_under_300ms(hub):
    times = []
    for _ in range(30):
        t0 = time.perf_counter()
        await hub.call("core.get_balance", {"account_id": "ACC-1001"}, customer_id="C001")
        times.append((time.perf_counter() - t0) * 1000)
    p95 = statistics.quantiles(times, n=20)[18]
    assert p95 < 300, f"p95 {p95:.0f} ms"


async def test_conn09_concurrent_calls_are_consistent(hub):
    results = await asyncio.gather(*[
        hub.call("core.get_balance", {"account_id": "ACC-1001"}, customer_id="C001") for _ in range(15)])
    assert {r["balance"] for r in results} == {125000.0}


async def test_conn10_reconnect_gives_clean_session():
    for _ in range(2):
        async with MCPHub() as h:
            assert (await h.call("core.get_balance", {"account_id": "ACC-1001"}, customer_id="C001"))["balance"] == 125000.0
