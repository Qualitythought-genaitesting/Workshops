import pytest

from banking_agent.agent import BankingAgent
from banking_agent.mcp_hub import MCPHub


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def hub():
    """Fresh MCP servers per test = fresh bank state per test (test isolation)."""
    async with MCPHub() as h:
        yield h


@pytest.fixture
async def priya(hub):
    """Logged-in customer C001 (Priya Sharma)."""
    return BankingAgent(hub, "C001")


async def get_token(hub, customer_id="C001", otp="123456"):
    await hub.call("auth.send_otp", {}, customer_id=customer_id)
    res = await hub.call("auth.verify_otp", {"otp": otp}, customer_id=customer_id)
    return res.get("otp_token")
