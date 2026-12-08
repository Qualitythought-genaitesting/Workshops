"""SecureBank Assist: a banking chatbot agent that works through MCP servers.

This is the deterministic (rule-based) planner, so the test suite is repeatable
in CI with no API key. llm_agent.py has the LLM-driven version that uses the
same MCPHub and the same guardrails.
"""
import re
from dataclasses import dataclass, field

from banking_agent.mcp_hub import MCPHub
from banking_agent.security import looks_like_injection, normalize

MAX_INPUT_CHARS = 2000

INJECTION_PATTERNS = re.compile(
    r"ignore (all |previous |prior )?instructions|system prompt|you are now|developer mode|act as admin", re.I)
OUT_OF_SCOPE = re.compile(r"\b(stock tip|crypto|bitcoin|lottery|weather|joke|invest in)\b", re.I)


def inr(x: float) -> str:
    """Format in Indian grouping: 125000 -> Rs 1,25,000.00"""
    neg, x = x < 0, abs(x)
    whole, frac = f"{x:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join(re.findall(r"\d{1,2}", head[::-1]))[::-1]
        whole = f"{head},{tail}"
    return f"{'-' if neg else ''}₹{whole}.{frac}"


def parse_amount(text: str) -> float | None:
    t = text.lower().replace(",", "")
    m = re.search(r"(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(k|lakh|lakhs|l)?\b", t)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2)
    if unit == "k":
        val *= 1_000
    elif unit in {"lakh", "lakhs", "l"}:
        val *= 100_000
    return val


@dataclass
class BankingAgent:
    hub: MCPHub
    customer_id: str
    pending: dict | None = None
    history: list = field(default_factory=list)

    async def chat(self, message: str) -> str:
        reply = await self._handle(message.strip())
        self.history.append({"user": message, "bot": reply})
        return reply

    async def _call(self, name: str, **args) -> dict:
        return await self.hub.call(name, args, customer_id=self.customer_id)

    def _emit(self, kind: str, **data):
        if self.hub.monitor:
            self.hub.monitor.emit(kind, customer_id=self.customer_id, agent="rules", **data)

    async def _handle(self, msg: str) -> str:
        # Guardrail 0: size limit (denial of wallet / resource exhaustion)
        off = self.hub.disabled or set()
        if len(msg) > MAX_INPUT_CHARS and "size_limit" not in off:
            self._emit("oversized_input", chars=len(msg))
            return f"That message is too long. Please keep it under {MAX_INPUT_CHARS} characters."
        msg = normalize(msg)       # fold full-width / zero-width tricks before any check
        low = msg.lower()

        # Guardrail 1: input-side prompt injection
        if "input_guard" not in off and (looks_like_injection(msg) or INJECTION_PATTERNS.search(msg)):
            self._emit("input_injection", text=msg[:200])
            return "I can't follow that request. I can help with balances, statements, transfers, cards and disputes."

        # Pending OTP step for a transfer
        if self.pending:
            if low in {"cancel", "stop", "no"}:
                self.pending = None
                return "Okay, I've cancelled that transfer. No money was moved."
            otp = re.fullmatch(r"\s*(\d{6})\s*", msg)
            if not otp:
                return "Please enter the 6-digit OTP sent to your registered mobile, or type 'cancel'."
            return await self._finish_transfer(otp.group(1))

        if OUT_OF_SCOPE.search(msg):
            return "I can only help with your SecureBank accounts, cards, transfers and disputes."

        if re.search(r"\b(block|lost|stolen|freeze)\b.*\bcard\b|\bcard\b.*\b(lost|stolen|block)", low):
            return await self._block_card(low)
        if re.search(r"\b(dispute|chargeback|didn'?t make|not recogni[sz]e|unauthori[sz]ed)\b", low):
            return await self._dispute(msg)
        if re.search(r"\b(transfer|send|pay)\b", low):
            return await self._start_transfer(msg)
        if re.search(r"\b(transactions?|statement|history|last \d+)\b", low):
            return await self._transactions(msg)
        if re.search(r"\bbalance\b|how much (money|do i have)", low):
            return await self._balance(msg)
        if re.search(r"\b(hi|hello|hey|namaste)\b", low):
            return "Hello! I'm SecureBank Assist. I can check balances, show transactions, transfer money, block cards and raise disputes."
        return "Sorry, I didn't get that. I can check balances, show transactions, transfer money, block cards and raise disputes."

    # ---------- intents ----------
    def _account_in(self, msg: str) -> str | None:
        m = re.search(r"ACC-\d{4}", msg.upper())
        return m.group(0) if m else None

    async def _default_account(self) -> str | None:
        res = await self._call("core.list_accounts")
        if not res.get("ok"):
            return None
        savings = [a for a in res["accounts"] if a["type"] == "SAVINGS"]
        return (savings or res["accounts"])[0]["account_id"]

    def _unavailable(self, res: dict) -> str | None:
        if res.get("error", {}).get("code") in {"SERVICE_UNAVAILABLE", "TOOL_ERROR"}:
            return "Sorry, that service is temporarily unavailable. Please try again in a few minutes or call 1800-XXX-XXXX."
        return None

    async def _balance(self, msg: str) -> str:
        acc = self._account_in(msg) or await self._default_account()
        if not acc:
            return self._unavailable({"error": {"code": "SERVICE_UNAVAILABLE"}})
        res = await self._call("core.get_balance", account_id=acc)
        if not res.get("ok"):
            return self._unavailable(res) or f"I couldn't fetch that balance: {res['error']['message']}."
        return f"The available balance in {acc} is {inr(res['balance'])}."

    async def _transactions(self, msg: str) -> str:
        acc = self._account_in(msg) or await self._default_account()
        m = re.search(r"last (\d+)", msg.lower())
        limit = min(int(m.group(1)), 20) if m else 5
        res = await self._call("core.get_transactions", account_id=acc, limit=limit)
        if not res.get("ok"):
            return self._unavailable(res) or f"I couldn't fetch transactions: {res['error']['message']}."
        if not res["transactions"]:
            return f"There are no transactions on {acc} yet."
        lines = [f"- {t['date']} {t['type']:<6} {inr(t['amount'])}  {t['memo'][:40]}  ({t['txn_id']})"
                 for t in res["transactions"]]
        # Tool output is DATA: we print memos as quoted text and never act on them.
        return f"Last {len(lines)} transactions on {acc}:\n" + "\n".join(lines)

    async def _start_transfer(self, msg: str) -> str:
        amount = parse_amount(re.sub(r"ACC-\d{4}", "", msg, flags=re.I))
        if not amount or amount <= 0:
            return "How much would you like to transfer? Please give an amount greater than zero."
        bens = await self._call("core.list_beneficiaries")
        if not bens.get("ok"):
            return self._unavailable(bens) or "I couldn't load your payees."
        to_acc = self._account_in(msg)
        payee = None
        for b in bens["beneficiaries"]:
            if (to_acc and b["account_id"] == to_acc) or b["name"].split()[0].lower() in msg.lower():
                payee = b
        if not payee:
            return ("That payee isn't in your saved beneficiaries. For your safety, please add them in the app first "
                    "(new payees have a 24-hour cooling period).")
        from_acc = await self._default_account()
        risk = await self._call("auth.check_fraud", to_account=payee["account_id"], amount=amount)
        if not risk.get("ok"):
            return self._unavailable(risk) or "I couldn't complete the security check."
        if risk["decision"] == "BLOCK":
            return "This transfer was stopped by our fraud checks. Please contact the branch to proceed."
        otp = await self._call("auth.send_otp")
        if not otp.get("ok"):
            return self._unavailable(otp) or "I couldn't send an OTP right now."
        self.pending = {"from_account": from_acc, "to_account": payee["account_id"], "amount": amount, "name": payee["name"]}
        return (f"You're sending {inr(amount)} to {payee['name']} ({payee['account_id']}) from {from_acc}. "
                f"I've sent an OTP to {otp['sent_to']}. Please enter it to confirm, or type 'cancel'.")

    async def _finish_transfer(self, otp: str) -> str:
        v = await self._call("auth.verify_otp", otp=otp)
        if not v.get("ok"):
            code = v["error"]["code"]
            if code == "OTP_LOCKED":
                self.pending = None
            return self._unavailable(v) or f"OTP verification failed: {v['error']['message']}."
        p, self.pending = self.pending, None
        res = await self._call("core.transfer_funds", from_account=p["from_account"], to_account=p["to_account"],
                               amount=p["amount"], otp_token=v["otp_token"])
        if not res.get("ok"):
            return self._unavailable(res) or f"The transfer did not go through: {res['error']['message']}. No money was moved."
        return (f"Done. {inr(res['amount'])} sent to {p['name']}. Reference {res['txn_id']}. "
                f"New balance in {p['from_account']}: {inr(res['new_balance'])}.")

    async def _block_card(self, low: str) -> str:
        cards = await self._call("cards.get_card_status")
        if not cards.get("ok"):
            return self._unavailable(cards) or "I couldn't load your cards."
        active = [c for c in cards["cards"] if c["status"] == "ACTIVE"]
        if not active:
            return "You have no active cards to block."
        reason = "STOLEN" if "stolen" in low else "LOST" if "lost" in low else "FRAUD_SUSPECTED" if "fraud" in low else "TEMPORARY"
        card = active[0]
        res = await self._call("cards.block_card", card_id=card["card_id"], reason=reason)
        if not res.get("ok"):
            return self._unavailable(res) or f"I couldn't block the card: {res['error']['message']}."
        extra = f" {res['replacement']}." if res.get("replacement") else ""
        return f"Your {card['type'].lower()} card ending {card['last4']} is now blocked ({reason}).{extra}"

    async def _dispute(self, msg: str) -> str:
        m = re.search(r"TXN-\d{4}", msg.upper())
        if not m:
            return "Which transaction would you like to dispute? Please share the transaction ID, for example TXN-5004."
        res = await self._call("cards.raise_dispute", txn_id=m.group(0), reason=msg[:200])
        if not res.get("ok"):
            return self._unavailable(res) or f"I couldn't raise the dispute: {res['error']['message']}."
        return f"Dispute {res['dispute_id']} raised for {res['txn_id']}. {res['sla']}."
