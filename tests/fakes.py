from types import SimpleNamespace
from typing import Any, cast

from openai import OpenAI
from pydantic import BaseModel

from skillpath.llm import LLM


class FakeClient:
    """Stands in for the SDK client. Returns or raises whatever the test hands it."""

    def __init__(self, outcome: object) -> None:
        self.outcome = outcome
        self.calls: list[dict[str, Any]] = []
        self.responses = SimpleNamespace(parse=self.parse)

    def parse(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def response(
    parsed: BaseModel | None, *, status: str = "completed", part: str = "text"
) -> SimpleNamespace:
    message = SimpleNamespace(type="message", content=[SimpleNamespace(type=part)])
    reasoning = SimpleNamespace(type="reasoning")
    return SimpleNamespace(status=status, output=[reasoning, message], output_parsed=parsed)


def llm_with(client: FakeClient, **options: Any) -> LLM:
    return LLM(api_key=None, model="test-model", timeout=5, client=cast(OpenAI, client), **options)
