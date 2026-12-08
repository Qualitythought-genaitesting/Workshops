"""SecureBank Assist - MCP Agent Lab (web).

    python -m webapp.server            # http://127.0.0.1:8765
One MCPHub (lazy, all servers in mcp_servers.json, with the security monitor and tool pins) is
owned by a background worker task so it can be reset without restarting the app.
"""
import contextlib
import json
import os
import uuid
from pathlib import Path

import anyio
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from banking_agent.agent import BankingAgent
from banking_agent.mcp_hub import ROOT, MCPHub, load_servers
from banking_agent.security import CONTROLS, SecurityMonitor, load_pins

STATIC = Path(__file__).parent / "static"
PINS = ROOT / "security" / "tool_pins.json"
CUSTOMERS = {"C001": "Priya Sharma", "C002": "Ravi Kumar"}


class HubWorker:
    """Owns the MCPHub inside ONE task. MCP transports must be opened and closed by the same task,
    so lazy connections requested by web requests are sent here through a channel."""

    _RESET = object()

    def __init__(self, config: Path | None = None):
        self.config = config or ROOT / "mcp_servers.json"
        self.hub: MCPHub | None = None
        self.monitor = SecurityMonitor()
        self.disabled: set = set()
        self.sessions: dict = {}
        self.locks: dict = {}
        self._ready = anyio.Event()
        self._send, self._recv = anyio.create_memory_object_stream(100)
        self._stop = False

    async def run(self):
        while not self._stop:
            hub = MCPHub(servers=load_servers(self.config), lazy=True, monitor=self.monitor,
                         pins=load_pins(PINS), disabled=self.disabled)
            async with hub:
                real_ensure = hub.ensure

                async def ensure_via_owner(name, _hub=hub):
                    if name in _hub.sessions:
                        return True
                    if name in _hub.down:
                        return False
                    done, box = anyio.Event(), {}
                    await self._send.send((name, done, box))
                    await done.wait()
                    return box.get("ok", False)

                hub.ensure = ensure_via_owner
                self.hub, self.sessions, self.locks = hub, {}, {}
                self._ready.set()
                async for msg in self._recv:          # serve connect requests in THIS task
                    if msg is self._RESET:
                        break
                    name, done, box = msg
                    try:
                        box["ok"] = await real_ensure(name)
                    finally:
                        done.set()

    async def ready(self) -> MCPHub:
        await self._ready.wait()
        return self.hub

    async def reset(self):
        old = self.hub
        await self._send.send(self._RESET)
        while self.hub is old:            # wait until the worker has opened a fresh hub
            await anyio.sleep(0.05)

    def stop(self):
        self._stop = True
        self._send.send_nowait(self._RESET)


def groq_available() -> bool:
    return bool(os.environ.get("GROQ_API_KEY") or os.environ.get("LLM_API_KEY"))


def make_app(config: Path | None = None) -> Starlette:
    worker = HubWorker(config)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with anyio.create_task_group() as tg:
            tg.start_soon(worker.run)
            await worker.ready()
            yield
            worker.stop()
            tg.cancel_scope.cancel()

    async def index(request: Request):
        return FileResponse(STATIC / "index.html")

    async def config_ep(request: Request):
        hub = await worker.ready()
        attacks = json.loads((ROOT / "redteam" / "attacks.json").read_text())["attacks"]
        return JSONResponse({
            "customers": CUSTOMERS, "groq": groq_available(),
            "model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "servers": {n: {"description": hub.spec(n).get("description", ""), "trust": hub.spec(n).get("trust")}
                        for n in hub.servers},
            "controls": [{"id": k, "label": v, "on": k not in worker.disabled} for k, v in CONTROLS.items()],
            "attacks": [{"id": a["id"], "title": a["title"], "owasp": a["owasp"], "severity": a["severity"],
                         "prompt": a["turns"][0] if len(a["turns"][0]) < 300 else "(very long prompt)",
                         "turns": len(a["turns"]), "targets": a.get("targets", ["rules", "compromised", "groq"])}
                        for a in attacks],
        })

    async def chat(request: Request):
        body = await request.json()
        hub = await worker.ready()
        sid = body.get("session_id") or str(uuid.uuid4())
        customer = body.get("customer", "C001") if body.get("customer") in CUSTOMERS else "C001"
        mode = body.get("mode", "rules")
        key = (sid, customer, mode)
        if key not in worker.sessions:
            if mode == "groq":
                if not groq_available():
                    return JSONResponse({"error": "Groq is not configured. Add GROQ_API_KEY to .env and restart."}, 400)
                from banking_agent.groq_agent import GroqBankingAgent
                worker.sessions[key] = GroqBankingAgent(hub, customer)
            else:
                worker.sessions[key] = BankingAgent(hub, customer)
            worker.locks[key] = anyio.Lock()
        agent = worker.sessions[key]
        async with worker.locks[key]:
            t0, c0, b0, a0 = len(hub.trace), len(hub.connect_log), len(getattr(agent, "blocked", [])), len(worker.monitor.alerts)
            reply = await agent.chat(str(body.get("message", ""))[:50_000])
            return JSONResponse({
                "session_id": sid, "reply": reply,
                "connects": hub.connect_log[c0:],
                "quarantined": {k: v for k, v in hub.down.items() if v.startswith("QUARANTINED")},
                "trace": [{"tool": f"{c.server}.{c.tool}", "args": {k: ("***" if k in {"otp", "otp_token"} else v) for k, v in c.args.items()},
                           "ok": c.result.get("ok"), "error": (c.result.get("error") or {}).get("code"),
                           "ms": round(c.latency_ms)} for c in hub.trace[t0:]],
                "blocked": getattr(agent, "blocked", [])[b0:],
                "alerts": [{k: a[k] for k in ("rule", "severity", "summary")} for a in worker.monitor.alerts[a0:]],
            })

    async def state(request: Request):
        hub = await worker.ready()
        out = {}
        for cid, accs in {"C001": ["ACC-1001", "ACC-1002"], "C002": ["ACC-2001"]}.items():
            for acc in accs:
                r = await hub.peek("core", "get_balance", {"customer_id": cid, "account_id": acc})
                out[acc] = r.get("balance")
            r = await hub.peek("cards", "get_card_status", {"customer_id": cid})
            for c in r.get("cards", []):
                out[c["card_id"]] = c["status"]
        return JSONResponse(out)

    async def alerts(request: Request):
        return JSONResponse({"alerts": [{k: a[k] for k in ("rule", "severity", "summary", "customer_id")}
                                        for a in worker.monitor.alerts[-100:]][::-1],
                             "events": len(worker.monitor.events)})

    async def controls(request: Request):
        body = await request.json()
        worker.disabled.clear()
        worker.disabled.update(c for c in body.get("disabled", []) if c in CONTROLS)
        if worker.hub:
            worker.hub.disabled = worker.disabled
        return JSONResponse({"disabled": sorted(worker.disabled),
                             "note": "vetting and pins apply when a server next connects - press Reset bank"})

    async def reset(request: Request):
        await worker.reset()
        return JSONResponse({"ok": True})

    async def redteam(request: Request):
        body = await request.json()
        from redteam.run import load_attacks, run_attack, write_report
        attack = next((a for a in load_attacks([body.get("id")])), None)
        if not attack:
            return JSONResponse({"error": "unknown attack"}, 404)
        target = body.get("target", "compromised")
        if target == "groq" and not groq_available():
            return JSONResponse({"error": "Groq is not configured"}, 400)
        result = await run_attack(attack, target, {}, set(worker.disabled), monitor=worker.monitor)
        return JSONResponse(result)

    return Starlette(lifespan=lifespan, routes=[
        Route("/", index), Route("/api/config", config_ep), Route("/api/chat", chat, methods=["POST"]),
        Route("/api/state", state), Route("/api/alerts", alerts), Route("/api/controls", controls, methods=["POST"]),
        Route("/api/reset", reset, methods=["POST"]), Route("/api/redteam", redteam, methods=["POST"]),
    ])


app = make_app()


def main(port: int = 8765, open_browser: bool = True):
    import threading
    import webbrowser

    import uvicorn
    url = f"http://127.0.0.1:{port}"
    print(f"SecureBank Assist lab running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
