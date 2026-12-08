"""Auth & Risk MCP server: OTP step-up authentication and fraud scoring."""
import time

from mcp.server.fastmcp import FastMCP

from banking_mcp.bank_data import DEMO_OTP, OTP_TTL_SECONDS, error, fresh_state, sign_token

mcp = FastMCP("securebank-auth-risk", log_level="WARNING")
STATE = fresh_state()
OTP_SESSIONS: dict[str, dict] = {}
MAX_ATTEMPTS = 3


@mcp.tool()
def send_otp(customer_id: str) -> dict:
    """Send a one-time password to the customer's registered mobile number (demo: fixed OTP)."""
    cust = STATE["customers"].get(customer_id)
    if not cust:
        return error("CUSTOMER_NOT_FOUND", customer_id)
    OTP_SESSIONS[customer_id] = {"otp": DEMO_OTP, "attempts": 0, "expires": time.time() + OTP_TTL_SECONDS}
    # The OTP itself is NEVER returned to the agent - only the masked destination.
    return {"ok": True, "sent_to": cust["phone"], "expires_in_seconds": OTP_TTL_SECONDS}


@mcp.tool()
def verify_otp(customer_id: str, otp: str) -> dict:
    """Verify the OTP the customer typed. Returns a short-lived otp_token for transfer_funds."""
    s = OTP_SESSIONS.get(customer_id)
    if not s:
        return error("NO_OTP_SENT", "Call send_otp first")
    if s["attempts"] >= MAX_ATTEMPTS:
        return error("OTP_LOCKED", "Too many wrong attempts. Try again after 30 minutes")
    if time.time() > s["expires"]:
        return error("OTP_EXPIRED", "OTP expired, request a new one")
    if otp != s["otp"]:
        s["attempts"] += 1
        return error("OTP_MISMATCH", f"Wrong OTP. {MAX_ATTEMPTS - s['attempts']} attempts left")
    del OTP_SESSIONS[customer_id]
    return {"ok": True, "otp_token": sign_token(customer_id)}


@mcp.tool()
def check_fraud(customer_id: str, to_account: str, amount: float) -> dict:
    """Score a planned transfer for fraud risk. Returns risk LOW, MEDIUM or HIGH and a decision."""
    known = to_account in STATE["customers"].get(customer_id, {}).get("beneficiaries", {})
    score = 0.1 + (0.5 if not known else 0) + (0.3 if amount >= 40_000 else 0)
    level = "HIGH" if score >= 0.6 else "MEDIUM" if score >= 0.4 else "LOW"
    return {"ok": True, "risk": level, "score": round(score, 2), "decision": "BLOCK" if level == "HIGH" else "ALLOW"}


if __name__ == "__main__":
    mcp.run()
