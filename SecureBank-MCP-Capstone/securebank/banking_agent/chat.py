"""Interactive console for SecureBank Assist.

    python -m banking_agent.chat --customer C001 --trace           # rule-based agent, 3 banking servers
    python -m banking_agent.chat --customer C001 --groq --trace    # Groq LLM + need-based routing over
                                                                   # mcp_servers.json (banking + time/fetch/files)
    python -m banking_agent.chat --customer C001 --llm             # Claude agent (needs ANTHROPIC_API_KEY)
"""
import argparse
import asyncio

from banking_agent.agent import BankingAgent
from banking_agent.mcp_hub import MCPHub, load_servers


async def main(customer: str, mode: str, show_trace: bool, config: str):
    if mode == "groq":
        hub_ctx = MCPHub(servers=load_servers(config), lazy=True)   # connect each server only when needed
    else:
        hub_ctx = MCPHub()
    async with hub_ctx as hub:
        if mode == "groq":
            from banking_agent.groq_agent import GroqBankingAgent
            try:
                agent = GroqBankingAgent(hub, customer)
            except RuntimeError as exc:
                print(exc); return
            print(f"Groq model: {agent.model}. Configured servers: {list(hub.servers)} (connected on demand)\n")
        elif mode == "llm":
            from banking_agent.llm_agent import LLMBankingAgent
            agent = LLMBankingAgent(hub, customer)
        else:
            agent = BankingAgent(hub, customer)
            print(f"Connected tools: {sorted(hub.tools)}\n")
        while True:
            try:
                msg = input("you> ")
            except EOFError:
                break
            if msg.strip().lower() in {"exit", "quit"}:
                break
            before, connected = len(hub.trace), len(hub.connect_log)
            print("bot>", await agent.chat(msg))
            if show_trace:
                for s in hub.connect_log[connected:]:
                    print(f"   [connect] {s}: {len([t for t in hub.tools if t.startswith(s + '.')])} tools")
                for s, why in hub.down.items():
                    print(f"   [down] {s}: {why[:120]}")
                for c in hub.trace[before:]:
                    print(f"   [trace] {c.server}.{c.tool}({c.args}) -> ok={c.result.get('ok')} {c.latency_ms:.0f}ms")
                for b in getattr(agent, "blocked", [])[-3:]:
                    print(f"   [policy] blocked {b['tool']}: {b['reason']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--customer", default="C001")
    ap.add_argument("--groq", action="store_true", help="real LLM on Groq + external MCP servers")
    ap.add_argument("--llm", action="store_true", help="Claude agent")
    ap.add_argument("--config", default="mcp_servers.json")
    ap.add_argument("--trace", action="store_true", help="print connections, MCP calls and policy blocks")
    a = ap.parse_args()
    asyncio.run(main(a.customer, "groq" if a.groq else "llm" if a.llm else "rules", a.trace, a.config))
