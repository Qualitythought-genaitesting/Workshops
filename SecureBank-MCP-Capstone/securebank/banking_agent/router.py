"""Need-based MCP routing: decide which servers a customer message needs.

Why: every tool you show the LLM costs tokens (Groq free tier has tight
tokens-per-minute limits), adds a chance of picking the wrong tool, and widens
the attack surface. So each turn the agent connects to and exposes only the
servers the message needs.
"""
from dataclasses import dataclass, field

BANKING = ("core", "cards", "auth")


@dataclass
class NeedRouter:
    specs: dict                                   # name -> spec from mcp_servers.json
    sticky_turns: int = 2                         # keep a server for follow-ups ("and the last 3?")
    _recent: dict = field(default_factory=dict)   # server -> turns left

    def route(self, message: str, transfer_pending: bool = False) -> list[str]:
        low = message.lower()
        needed = [n for n, s in self.specs.items()
                  if s.get("always") or any(tag in low for tag in s.get("tags", []))]
        if transfer_pending:                      # OTP step needs auth + core even for "123456"
            needed += ["auth", "core"]
        carried = [n for n, left in self._recent.items() if left > 0]
        chosen = needed + carried
        if not chosen:                            # unknown intent: banking servers only, never external
            chosen = needed = [n for n in BANKING if n in self.specs]
        chosen = [n for n in dict.fromkeys(chosen) if n in self.specs]
        # age the carried servers; refresh only the ones this message actually needed
        self._recent = {n: left - 1 for n, left in self._recent.items() if left > 1}
        for n in needed:
            self._recent[n] = self.sticky_turns
        return chosen
