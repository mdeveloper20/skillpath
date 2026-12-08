import httpx2
import openai
import pytest
from fakes import FakeClient, llm_with, response
from pydantic import BaseModel, SecretStr, ValidationError

from skillpath.config import Settings
from skillpath.llm import LLM, FailureReason, LLMError

REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")


class Answer(BaseModel):
    text: str


HELLO = Answer(text="hello")


def status_error(error: type[openai.APIStatusError], code: int) -> openai.APIStatusError:
    return error("failed", response=httpx2.Response(code, request=REQUEST), body=None)


def invalid_answer() -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        Answer.model_validate({})
    return caught.value


def test_answer_is_returned_parsed() -> None:
    client = FakeClient(response(HELLO))

    answer = llm_with(client).ask(Answer, instructions="Be brief.", prompt="Say hello.")

    assert answer == HELLO
    (call,) = client.calls
    assert (call["model"], call["text_format"], call["store"]) == ("test-model", Answer, False)


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (openai.APITimeoutError(request=REQUEST), FailureReason.TIMEOUT),
        (openai.APIConnectionError(request=REQUEST), FailureReason.UNREACHABLE),
        (status_error(openai.RateLimitError, 429), FailureReason.RATE_LIMITED),
        (status_error(openai.AuthenticationError, 401), FailureReason.REJECTED),
        (status_error(openai.InternalServerError, 500), FailureReason.REJECTED),
        (invalid_answer(), FailureReason.INVALID),
        (response(HELLO, status="incomplete"), FailureReason.INCOMPLETE),
        (response(None, part="refusal"), FailureReason.REFUSED),
        (response(None), FailureReason.INVALID),
    ],
)
def test_every_failure_becomes_one_error_with_a_reason(
    outcome: object, reason: FailureReason
) -> None:
    with pytest.raises(LLMError) as caught:
        llm_with(FakeClient(outcome)).ask(Answer, instructions="", prompt="")

    assert caught.value.reason is reason


def test_without_a_key_no_call_is_made() -> None:
    llm = LLM(api_key=None, model="test-model", timeout=5)

    assert llm.unavailable is FailureReason.NOT_CONFIGURED
    with pytest.raises(LLMError) as caught:
        llm.ask(Answer, instructions="", prompt="")
    assert caught.value.reason is FailureReason.NOT_CONFIGURED


def test_fault_switch_fails_before_the_client_is_used() -> None:
    client = FakeClient(response(HELLO))
    llm = llm_with(client, fault=FailureReason.TIMEOUT)

    with pytest.raises(LLMError) as caught:
        llm.ask(Answer, instructions="", prompt="")

    assert caught.value.reason is FailureReason.TIMEOUT
    assert client.calls == []


def test_key_is_read_from_the_environment_and_never_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-value")
    monkeypatch.setenv("SKILLPATH_LLM_FAULT", "rate_limited")

    settings = Settings()

    assert settings.openai_api_key == SecretStr("sk-test-value")
    assert "sk-test-value" not in repr(settings)
    assert settings.llm_fault is FailureReason.RATE_LIMITED


def test_blank_key_counts_as_no_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", " ")

    settings = Settings()

    assert settings.openai_api_key is None
    llm = LLM(api_key=settings.openai_api_key, model="any", timeout=1)
    assert llm.unavailable is FailureReason.NOT_CONFIGURED
