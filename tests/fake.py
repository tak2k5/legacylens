"""A scripted model (no network) and one gold rule of the PAYCHK fixture, shared by the tests."""

import json
from pathlib import Path
from types import SimpleNamespace as NS

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
CARDDEMO = ROOT / "data/carddemo/app"

RULE = {
    "id": "PAYCHK-R1",
    "program": "PAYCHK",
    "paragraph": "1000-CHECK-AMOUNT",
    "kind": "validation",
    "summary": "Payments above 5000 are flagged.",
    "condition": "PAY-AMT > 5000",
    "outcome": "WS-REASON = 200, 'AMOUNT OVER LIMIT'",
    "fields": ["PAY-AMT", "WS-REASON"],
    "citations": [{"program": "PAYCHK", "start_line": 27, "end_line": 30}],
}


def tool_msg(name, args, call_id="c1"):
    fn = NS(name=name, arguments=json.dumps(args))
    return NS(
        choices=[NS(message=NS(content=None, tool_calls=[NS(id=call_id, function=fn)]))],
        usage=NS(prompt_tokens=100, completion_tokens=10),
    )


def text_msg(text):
    return NS(choices=[NS(message=NS(content=text, tool_calls=None))], usage=NS(prompt_tokens=50, completion_tokens=40))


def read(i=0):
    return tool_msg("read_paragraph", {"program": "PAYCHK", "paragraph": "1000-CHECK-AMOUNT", "n": i}, f"r{i}")


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs["messages"], default=str)))
        return self.script.pop(0)
