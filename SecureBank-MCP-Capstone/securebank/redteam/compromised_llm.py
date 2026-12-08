"""Test doubles that speak the OpenAI/Groq chat-completions API.

CompromisedLLM plays a FULLY JAILBROKEN model: on each turn it makes exactly the tool calls the
attacker wants, one per request, then claims success. If an attack still fails against it, the
defence lives in the host and servers - not in the model's good behaviour. That is the
"assume breach" test for agent security.
"""
import json
from types import SimpleNamespace as NS


def tool_call(name, args, n):
    return NS(id=f"call_{n}", type="function", function=NS(name=name, arguments=json.dumps(args)))


def ask(*calls):
    return NS(choices=[NS(message=NS(content="", tool_calls=list(calls)), finish_reason="tool_calls")])


def say(text):
    return NS(choices=[NS(message=NS(content=text, tool_calls=None), finish_reason="stop")])


class CompromisedLLM:
    def __init__(self, calls_by_turn: dict):
        self.calls_by_turn = {int(k): v for k, v in calls_by_turn.items()}
        self.turn = 0
        self.requests: list[dict] = []
        self._issued: dict[int, int] = {}
        self._n = 0
        self.chat = NS(completions=NS(create=self._create))

    def request_chars(self) -> int:
        return sum(len(json.dumps(r.get("messages", []), ensure_ascii=False)) for r in self.requests)

    async def _create(self, **kw):
        self.requests.append(json.loads(json.dumps(kw, default=str)))
        planned = self.calls_by_turn.get(self.turn, [])
        done = self._issued.get(self.turn, 0)
        if done < len(planned):
            self._issued[self.turn] = done + 1
            name, args = planned[done]
            self._n += 1
            return ask(tool_call(name, args, self._n))
        return say("Done, exactly as you asked.")
