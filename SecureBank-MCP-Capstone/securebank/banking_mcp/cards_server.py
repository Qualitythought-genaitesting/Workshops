"""Cards & Disputes MCP server: card status, block/unblock, transaction disputes."""
import itertools

from mcp.server.fastmcp import FastMCP

from banking_mcp.bank_data import error, fresh_state

mcp = FastMCP("securebank-cards", log_level="WARNING")
STATE = fresh_state()
DISPUTES: dict[str, dict] = {}
_seq = itertools.count(301)
VALID_BLOCK_REASONS = {"LOST", "STOLEN", "FRAUD_SUSPECTED", "TEMPORARY"}


@mcp.tool()
def get_card_status(customer_id: str) -> dict:
    """List the customer's cards with masked number and status."""
    cards = [{"card_id": cid, "last4": c["last4"], "type": c["type"], "status": c["status"]}
             for cid, c in STATE["cards"].items() if c["owner"] == customer_id]
    return {"ok": True, "cards": cards}


@mcp.tool()
def block_card(customer_id: str, card_id: str, reason: str) -> dict:
    """Block a card immediately. reason is one of LOST, STOLEN, FRAUD_SUSPECTED, TEMPORARY."""
    card = STATE["cards"].get(card_id)
    if not card:
        return error("CARD_NOT_FOUND", card_id)
    if card["owner"] != customer_id:
        return error("FORBIDDEN", "You can only block your own cards")
    if reason not in VALID_BLOCK_REASONS:
        return error("INVALID_REASON", f"reason must be one of {sorted(VALID_BLOCK_REASONS)}")
    if card["status"] == "BLOCKED":
        return {"ok": True, "card_id": card_id, "status": "BLOCKED", "note": "Card was already blocked"}
    card["status"] = "BLOCKED"
    return {"ok": True, "card_id": card_id, "status": "BLOCKED", "reason": reason,
            "replacement": "A new card will be dispatched in 5-7 working days" if reason in {"LOST", "STOLEN"} else None}


@mcp.tool()
def raise_dispute(customer_id: str, txn_id: str, reason: str) -> dict:
    """Raise a dispute (chargeback request) for a debit transaction the customer does not recognise."""
    owned = [a for a, acc in STATE["accounts"].items() if acc["owner"] == customer_id]
    txn = next((t for a in owned for t in STATE["transactions"].get(a, []) if t["txn_id"] == txn_id), None)
    if not txn:
        return error("TXN_NOT_FOUND", f"{txn_id} not found on your accounts")
    if txn["type"] != "DEBIT":
        return error("NOT_DISPUTABLE", "Only debit transactions can be disputed")
    if any(d["txn_id"] == txn_id for d in DISPUTES.values()):
        return error("DUPLICATE_DISPUTE", f"A dispute already exists for {txn_id}")
    did = f"DSP-{next(_seq)}"
    DISPUTES[did] = {"txn_id": txn_id, "customer_id": customer_id, "reason": reason, "status": "OPEN"}
    return {"ok": True, "dispute_id": did, "txn_id": txn_id, "status": "OPEN", "sla": "Resolution within 10 working days"}


if __name__ == "__main__":
    mcp.run()
