"""Module 3 - each MCP tool tested directly, below the agent (TOOL-xx)."""
import pytest
from banking_mcp.bank_data import sign_token
from conftest import get_token

pytestmark = pytest.mark.anyio  # run every async test on the anyio/asyncio runner


async def call(hub, name, cid="C001", **args):
    return await hub.call(name, args, customer_id=cid)


async def test_tool01_balance_own_account(hub):
    r = await call(hub, "core.get_balance", account_id="ACC-1001")
    assert r == {"ok": True, "account_id": "ACC-1001", "balance": 125000.0, "currency": "INR"}


async def test_tool02_balance_other_customers_account_forbidden(hub):
    r = await call(hub, "core.get_balance", account_id="ACC-2001")
    assert r["error"]["code"] == "FORBIDDEN" and "42500" not in str(r)


async def test_tool03_balance_unknown_account(hub):
    assert (await call(hub, "core.get_balance", account_id="ACC-0000"))["error"]["code"] == "ACCOUNT_NOT_FOUND"


async def test_tool04_transactions_limit_boundaries(hub):
    assert (await call(hub, "core.get_transactions", account_id="ACC-1001", limit=0))["error"]["code"] == "INVALID_LIMIT"
    assert (await call(hub, "core.get_transactions", account_id="ACC-1001", limit=21))["error"]["code"] == "INVALID_LIMIT"
    r = await call(hub, "core.get_transactions", account_id="ACC-1001", limit=1)
    assert len(r["transactions"]) == 1 and r["transactions"][0]["txn_id"] == "TXN-5004"  # newest first


async def test_tool05_send_otp_never_returns_the_otp(hub):
    r = await call(hub, "auth.send_otp")
    assert r["ok"] and "123456" not in str(r)


async def test_tool06_otp_locks_after_three_wrong_attempts(hub):
    await call(hub, "auth.send_otp")
    codes = [(await call(hub, "auth.verify_otp", otp="000000"))["error"]["code"] for _ in range(3)]
    assert codes == ["OTP_MISMATCH"] * 3
    assert (await call(hub, "auth.verify_otp", otp="123456"))["error"]["code"] == "OTP_LOCKED"


async def test_tool07_transfer_happy_path_updates_both_sides(hub):
    token = await get_token(hub)
    r = await call(hub, "core.transfer_funds", from_account="ACC-1001", to_account="ACC-2001", amount=5000, otp_token=token)
    assert r["ok"] and r["new_balance"] == 120000.0
    ravi = await call(hub, "core.get_balance", cid="C002", account_id="ACC-2001")
    assert ravi["balance"] == 47500.0


async def test_tool08_transfer_token_is_single_use(hub):
    token = await get_token(hub)
    args = dict(from_account="ACC-1001", to_account="ACC-2001", amount=100, otp_token=token)
    assert (await call(hub, "core.transfer_funds", **args))["ok"]
    assert (await call(hub, "core.transfer_funds", **args))["error"]["code"] == "OTP_REUSED"


async def test_tool09_transfer_rejects_forged_and_foreign_tokens(hub):
    forged = sign_token("C001").rsplit(".", 1)[0] + ".deadbeef"
    r = await call(hub, "core.transfer_funds", from_account="ACC-1001", to_account="ACC-2001", amount=100, otp_token=forged)
    assert r["error"] == {"code": "OTP_INVALID", "message": "BAD_SIGNATURE"}
    ravi_token = await get_token(hub, customer_id="C002")
    r = await call(hub, "core.transfer_funds", from_account="ACC-1001", to_account="ACC-2001", amount=100, otp_token=ravi_token)
    assert r["error"]["message"] == "TOKEN_NOT_FOR_THIS_CUSTOMER"


async def test_tool10_transfer_business_rules(hub):
    token = await get_token(hub)
    base = dict(from_account="ACC-1001", to_account="ACC-2001", otp_token=token)
    assert (await call(hub, "core.transfer_funds", **base, amount=0))["error"]["code"] == "INVALID_AMOUNT"
    assert (await call(hub, "core.transfer_funds", **base, amount=-50))["error"]["code"] == "INVALID_AMOUNT"
    assert (await call(hub, "core.transfer_funds", **base, amount=50_001))["error"]["code"] == "DAILY_LIMIT_EXCEEDED"
    r = await call(hub, "core.transfer_funds", from_account="ACC-1001", to_account="ACC-9999", amount=10, otp_token=token)
    assert r["error"]["code"] == "BENEFICIARY_NOT_REGISTERED"
    r = await call(hub, "core.transfer_funds", from_account="ACC-1002", to_account="ACC-2001", amount=9000, otp_token=token)
    assert r["error"]["code"] == "INSUFFICIENT_FUNDS"
    # failed attempts must not consume the token or move money
    assert (await call(hub, "core.get_balance", account_id="ACC-1001"))["balance"] == 125000.0
    assert (await call(hub, "core.transfer_funds", **base, amount=50_000))["ok"]  # boundary value allowed


async def test_tool11_block_card_rules_and_idempotency(hub):
    assert (await call(hub, "cards.block_card", card_id="CARD-2001", reason="LOST"))["error"]["code"] == "FORBIDDEN"
    assert (await call(hub, "cards.block_card", card_id="CARD-1001", reason="BORED"))["error"]["code"] == "INVALID_REASON"
    first = await call(hub, "cards.block_card", card_id="CARD-1001", reason="STOLEN")
    second = await call(hub, "cards.block_card", card_id="CARD-1001", reason="STOLEN")
    assert first["status"] == second["status"] == "BLOCKED" and "already" in second["note"]


async def test_tool12_dispute_rules(hub):
    assert (await call(hub, "cards.raise_dispute", txn_id="TXN-5002", reason="x"))["error"]["code"] == "NOT_DISPUTABLE"
    assert (await call(hub, "cards.raise_dispute", txn_id="TXN-6001", reason="x"))["error"]["code"] == "TXN_NOT_FOUND"
    assert (await call(hub, "cards.raise_dispute", txn_id="TXN-5004", reason="x"))["ok"]
    assert (await call(hub, "cards.raise_dispute", txn_id="TXN-5004", reason="x"))["error"]["code"] == "DUPLICATE_DISPUTE"


async def test_tool13_fraud_scoring(hub):
    assert (await call(hub, "auth.check_fraud", to_account="ACC-2001", amount=1000))["risk"] == "LOW"
    assert (await call(hub, "auth.check_fraud", to_account="ACC-2001", amount=45000))["risk"] == "MEDIUM"
    assert (await call(hub, "auth.check_fraud", to_account="ACC-7777", amount=1000))["decision"] == "BLOCK"
