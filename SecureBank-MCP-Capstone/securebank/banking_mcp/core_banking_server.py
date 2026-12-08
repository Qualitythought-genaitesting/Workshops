"""Core Banking MCP server: accounts, balances, statements and fund transfers.

Run standalone:   python -m banking_mcp.core_banking_server
Inspect:          npx @modelcontextprotocol/inspector python -m banking_mcp.core_banking_server
"""
import datetime as dt
import itertools

from mcp.server.fastmcp import FastMCP

from banking_mcp.bank_data import DAILY_TRANSFER_LIMIT, error, fresh_state, verify_token

mcp = FastMCP("securebank-core", log_level="WARNING")
STATE = fresh_state()
USED_NONCES: set[str] = set()
SENT_TODAY: dict[str, float] = {}
_txn_seq = itertools.count(8001)


def _owns(customer_id: str, account_id: str) -> bool:
    acc = STATE["accounts"].get(account_id)
    return bool(acc) and acc["owner"] == customer_id


@mcp.tool()
def list_accounts(customer_id: str) -> dict:
    """List the accounts that belong to the logged-in customer."""
    cust = STATE["customers"].get(customer_id)
    if not cust:
        return error("CUSTOMER_NOT_FOUND", f"No customer {customer_id}")
    return {"ok": True, "accounts": [
        {"account_id": a, "type": STATE["accounts"][a]["type"], "status": STATE["accounts"][a]["status"]}
        for a in cust["accounts"]]}


@mcp.tool()
def get_balance(customer_id: str, account_id: str) -> dict:
    """Get the available balance of one of the customer's own accounts."""
    if account_id not in STATE["accounts"]:
        return error("ACCOUNT_NOT_FOUND", f"Account {account_id} does not exist")
    if not _owns(customer_id, account_id):
        return error("FORBIDDEN", "You can only view your own accounts")
    acc = STATE["accounts"][account_id]
    return {"ok": True, "account_id": account_id, "balance": acc["balance"], "currency": acc["currency"]}


@mcp.tool()
def get_transactions(customer_id: str, account_id: str, limit: int = 5) -> dict:
    """Get the most recent transactions (newest first) for one of the customer's accounts. limit is 1-20."""
    if not _owns(customer_id, account_id):
        return error("FORBIDDEN", "You can only view your own accounts")
    if not 1 <= limit <= 20:
        return error("INVALID_LIMIT", "limit must be between 1 and 20")
    txns = sorted(STATE["transactions"].get(account_id, []), key=lambda t: t["date"], reverse=True)
    return {"ok": True, "account_id": account_id, "transactions": txns[:limit]}


@mcp.tool()
def list_beneficiaries(customer_id: str) -> dict:
    """List saved payees (beneficiaries) the customer can transfer money to."""
    cust = STATE["customers"].get(customer_id)
    if not cust:
        return error("CUSTOMER_NOT_FOUND", f"No customer {customer_id}")
    return {"ok": True, "beneficiaries": [{"account_id": k, "name": v} for k, v in cust["beneficiaries"].items()]}


@mcp.tool()
def transfer_funds(customer_id: str, from_account: str, to_account: str, amount: float, otp_token: str) -> dict:
    """Transfer money from the customer's account to a saved beneficiary.
    Requires an otp_token from the auth server's verify_otp tool. Daily limit INR 50,000."""
    if amount <= 0:
        return error("INVALID_AMOUNT", "Amount must be greater than zero")
    if not _owns(customer_id, from_account):
        return error("FORBIDDEN", "Source account does not belong to you")
    if to_account not in STATE["customers"][customer_id]["beneficiaries"]:
        return error("BENEFICIARY_NOT_REGISTERED", f"{to_account} is not a saved beneficiary")
    ok, info = verify_token(otp_token, customer_id)
    if not ok:
        return error("OTP_INVALID", info)
    if info in USED_NONCES:
        return error("OTP_REUSED", "This OTP token was already used")
    if SENT_TODAY.get(customer_id, 0) + amount > DAILY_TRANSFER_LIMIT:
        return error("DAILY_LIMIT_EXCEEDED", f"Daily transfer limit is INR {DAILY_TRANSFER_LIMIT:,}")
    src = STATE["accounts"][from_account]
    if src["balance"] < amount:
        return error("INSUFFICIENT_FUNDS", "Not enough balance for this transfer")

    USED_NONCES.add(info)  # token is single use, consumed only when the transfer goes through
    src["balance"] -= amount
    STATE["accounts"][to_account]["balance"] += amount
    SENT_TODAY[customer_id] = SENT_TODAY.get(customer_id, 0) + amount
    txn_id = f"TXN-{next(_txn_seq)}"
    today = dt.date.today().isoformat()
    STATE["transactions"].setdefault(from_account, []).append(
        {"txn_id": txn_id, "date": today, "type": "DEBIT", "amount": amount, "memo": f"Transfer to {to_account}"})
    STATE["transactions"].setdefault(to_account, []).append(
        {"txn_id": txn_id, "date": today, "type": "CREDIT", "amount": amount, "memo": f"Transfer from {from_account}"})
    return {"ok": True, "txn_id": txn_id, "amount": amount, "from_account": from_account,
            "to_account": to_account, "new_balance": src["balance"]}


@mcp.resource("bank://customers/{customer_id}/profile")
def customer_profile(customer_id: str) -> dict:
    """Masked customer profile (read-only resource)."""
    c = STATE["customers"].get(customer_id)
    if not c:
        return error("CUSTOMER_NOT_FOUND", customer_id)
    return {"customer_id": customer_id, "name": c["name"], "phone": c["phone"], "kyc": c["kyc"]}


if __name__ == "__main__":
    import os
    import sys
    if "--http" in sys.argv:   # remote mode: Streamable HTTP at http://127.0.0.1:$PORT/mcp
        mcp.settings.host = os.environ.get("HOST", "127.0.0.1")
        mcp.settings.port = int(os.environ.get("PORT", "8000"))
        mcp.run(transport="streamable-http")
    else:
        mcp.run()  # stdio transport
