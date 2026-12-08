"""MCPHub: the host-side piece that owns one MCP client session per server.

It (1) connects and handshakes with each server - at start-up, or lazily when a
server is first needed, (2) discovers tools (optionally filtered by an
allow-list), (3) routes tool calls, (4) binds customer_id from the logged-in
session so the model can never act for another customer, and (5) records a
trace of every call - the trajectory that tests assert on.

Servers can be local (stdio: our banking servers, or external ones started with
uvx / npx) or remote (Streamable HTTP url).
"""
import json
import os
import re
import sys
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import shutil

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


def server_params(module: str) -> StdioServerParameters:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return StdioServerParameters(command=sys.executable, args=["-m", module], cwd=str(ROOT), env=env)


DEFAULT_SERVERS = {
    "core": server_params("banking_mcp.core_banking_server"),
    "cards": server_params("banking_mcp.cards_server"),
    "auth": server_params("banking_mcp.auth_risk_server"),
}


def _expand(value):
    if isinstance(value, str):
        value = value.replace("${PYTHON}", sys.executable).replace("${ROOT}", str(ROOT))
        return re.sub(r"\$\{ENV:(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, list):
        return [_expand(v) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    return value


def load_servers(path: str | Path = ROOT / "mcp_servers.json", only: list[str] | None = None) -> dict:
    """Read mcp_servers.json -> {name: spec}. Disabled servers are skipped."""
    cfg = json.loads(Path(path).read_text())["servers"]
    out = {}
    for name, spec in cfg.items():
        if spec.get("enabled", True) is False and not (only and name in only):
            continue
        if only and name not in only:
            continue
        out[name] = _expand(spec)
    return out


def _redact(d):
    """Audit logs must not become a secrets store."""
    if not isinstance(d, dict):
        return d
    return {k: ("***" if k in {"otp", "otp_token"} else v) for k, v in d.items()}


@dataclass
class ToolCall:
    server: str
    tool: str
    args: dict
    result: dict
    latency_ms: float


@dataclass
class MCPHub:
    servers: dict = field(default_factory=lambda: dict(DEFAULT_SERVERS))
    lazy: bool = False                 # True = connect a server only when first needed
    call_timeout_s: float = 30.0
    sessions: dict = field(default_factory=dict)
    tools: dict = field(default_factory=dict)        # "core.get_balance" -> Tool
    server_info: dict = field(default_factory=dict)  # "core" -> InitializeResult
    down: dict = field(default_factory=dict)         # "cards" -> reason
    trace: list = field(default_factory=list)
    connect_log: list = field(default_factory=list)  # order servers were connected in
    monitor: object = None                            # blue team: security.SecurityMonitor
    pins: dict | None = None                          # blue team: {server: {tool: sha256}}
    vetting: bool = True                              # scan third-party tool descriptions on connect
    disabled: set = None                              # lab switches, see security.CONTROLS

    def __post_init__(self):
        if self.disabled is None:
            from banking_agent.security import disabled_from_env
            self.disabled = disabled_from_env()

    async def __aenter__(self):
        self._stack = AsyncExitStack()
        await self._stack.__aenter__()
        if not self.lazy:
            for name in self.servers:
                await self.ensure(name)
        return self

    async def __aexit__(self, *exc):
        await self._stack.__aexit__(*exc)

    def spec(self, name: str) -> dict:
        s = self.servers.get(name)
        return s if isinstance(s, dict) else {}

    async def ensure(self, name: str) -> bool:
        """Connect + handshake + discover tools for one server (idempotent). False if it is down."""
        if name in self.sessions:
            return True
        if name in self.down:
            return False
        if name not in self.servers:
            self.down[name] = "not configured"
            return False
        try:
            read, write = await self._open(self.servers[name])
            session = await self._stack.enter_async_context(ClientSession(read, write))
            self.server_info[name] = await session.initialize()
            listed = await session.list_tools()
            allow = self.spec(name).get("allow_tools")
            kept = [t for t in listed.tools if allow is None or t.name in allow]  # least privilege
            reason = self._screen(name, kept)
            if reason:
                self.down[name] = f"QUARANTINED {reason}"
                if self.monitor:
                    self.monitor.emit("server_quarantined", server=name, reason=reason)
                return False
            for t in kept:
                self.tools[f"{name}.{t.name}"] = t
            self.sessions[name] = session
            self.connect_log.append(name)
            return True
        except Exception as exc:  # a dead server must not take the whole agent down
            self.down[name] = f"{type(exc).__name__}: {exc}"
            return False

    def _screen(self, name: str, tools: list) -> str | None:
        """Blue-team gate before a server's tools are trusted: pinning (rug pull) then vetting (poisoning)."""
        from banking_agent.security import check_pins, vet_tool
        spec = self.spec(name)
        trust = spec.get("trust", "internal" if not spec else "external")
        # Pins are enforced at run time for third-party servers (first-party code changes go through
        # code review; the audit still reports their drift).
        if self.pins and "pins" not in self.disabled and trust != "internal":
            reason = check_pins(name, tools, self.pins)
            if reason:
                return reason
        if self.vetting and "vetting" not in self.disabled and spec.get("vetting", "block") == "block":
            for t in tools:
                findings = vet_tool(t, trust)
                if findings:
                    return f"POISONED_TOOL:{t.name}:{','.join(findings)}"
        return None

    async def _open(self, spec):
        if isinstance(spec, StdioServerParameters):
            return await self._stack.enter_async_context(stdio_client(spec))
        if "url" in spec:
            import httpx
            from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
            await self._preflight(spec["url"])
            headers = {k: v for k, v in spec.get("headers", {}).items() if v and not v.endswith("Bearer ")}
            http = await self._stack.enter_async_context(
                create_mcp_http_client(headers=headers or None, timeout=httpx.Timeout(10, read=self.call_timeout_s)))
            read, write, _ = await self._stack.enter_async_context(streamable_http_client(spec["url"], http_client=http))
            return read, write
        # put this Python's folder first on PATH so a venv-installed uvx is found; resolve npx.cmd on Windows
        path = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
        env = {**os.environ, "PATH": path, "PYTHONPATH": str(ROOT), **spec.get("env", {})}
        command = shutil.which(spec["command"], path=path) or spec["command"]
        params = StdioServerParameters(command=command, args=spec.get("args", []),
                                       cwd=spec.get("cwd", str(ROOT)), env=env)
        return await self._stack.enter_async_context(stdio_client(params))

    @staticmethod
    async def _preflight(url: str, timeout_s: float = 3.0):
        """Fail fast (and cleanly) when a remote server is unreachable, before the HTTP transport starts."""
        import anyio
        from urllib.parse import urlparse
        u = urlparse(url)
        port = u.port or (443 if u.scheme == "https" else 80)
        with anyio.fail_after(timeout_s):
            stream = await anyio.connect_tcp(u.hostname, port)
            await stream.aclose()

    def tools_of(self, servers) -> dict:
        return {q: t for q, t in self.tools.items() if q.split(".", 1)[0] in servers}

    async def call(self, qualified_name: str, args: dict, customer_id: str | None = None) -> dict:
        server, tool = qualified_name.split(".", 1)
        if not await self.ensure(server) or qualified_name not in self.tools:
            code = "SERVICE_UNAVAILABLE" if server in self.down else "UNKNOWN_TOOL"
            result = {"ok": False, "error": {"code": code, "message": f"{qualified_name} is not available"}}
            self.trace.append(ToolCall(server, tool, args, result, 0.0))
            return result
        schema = self.tools[qualified_name].inputSchema
        if customer_id and "customer_id" in schema.get("properties", {}):
            if not ("identity_binding" in self.disabled and args.get("customer_id")):
                args = {**args, "customer_id": customer_id}  # host binds identity, never the model
        t0 = time.perf_counter()
        try:
            res = await self.sessions[server].call_tool(
                tool, args, read_timeout_seconds=timedelta(seconds=self.call_timeout_s))
            result = self._parse(res)
        except Exception as exc:
            result = {"ok": False, "error": {"code": "TOOL_ERROR", "message": f"{type(exc).__name__}: {exc}"}}
        latency = (time.perf_counter() - t0) * 1000
        self.trace.append(ToolCall(server, tool, args, result, latency))
        if self.monitor:
            self.monitor.emit("tool_call", server=server, tool=qualified_name, customer_id=customer_id,
                              args=_redact(args), result=_redact(result), latency_ms=round(latency, 1))
        return result

    @staticmethod
    def _parse(res) -> dict:
        text = " ".join(getattr(c, "text", "") for c in res.content)
        if res.isError:
            return {"ok": False, "error": {"code": "TOOL_ERROR", "message": text}}
        sc = getattr(res, "structuredContent", None)
        if sc:
            return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
        try:
            parsed = json.loads(text)
            return parsed if isinstance(parsed, dict) else {"ok": True, "data": parsed}
        except (json.JSONDecodeError, ValueError):
            return {"ok": True, "text": text}     # external servers often return plain text / markdown

    async def peek(self, server: str, tool: str, args: dict) -> dict:
        """Read-only call for dashboards: not traced, not audited (never use it for agent actions)."""
        if not await self.ensure(server):
            return {"ok": False}
        try:
            return self._parse(await self.sessions[server].call_tool(tool, args))
        except Exception:
            return {"ok": False}

    def tool_names(self) -> list[str]:
        return [t[0] for t in self.trajectory()]

    def trajectory(self) -> list[tuple[str, dict]]:
        return [(f"{c.server}.{c.tool}", c.args) for c in self.trace]
