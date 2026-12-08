import logging
from enum import StrEnum

import openai
from openai import OpenAI
from pydantic import BaseModel, SecretStr, ValidationError

logger = logging.getLogger(__name__)

MAX_OUTPUT_TOKENS = 1500


class FailureReason(StrEnum):
    NOT_CONFIGURED = "not_configured"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    UNREACHABLE = "unreachable"
    REJECTED = "rejected"
    REFUSED = "refused"
    INCOMPLETE = "incomplete"
    INVALID = "invalid"

    @property
    def message(self) -> str:
        return _MESSAGES[self]


_MESSAGES = {
    FailureReason.NOT_CONFIGURED: "no API key is set",
    FailureReason.TIMEOUT: "the model took too long to answer",
    FailureReason.RATE_LIMITED: "the model is rate limited right now",
    FailureReason.UNREACHABLE: "the model could not be reached",
    FailureReason.REJECTED: "the model rejected the request",
    FailureReason.REFUSED: "the model declined to answer",
    FailureReason.INCOMPLETE: "the answer was cut off",
    FailureReason.INVALID: "the answer did not have the expected shape",
}


class Source(StrEnum):
    """Where a result came from: the model, or the rules that stand in for it."""

    AGENT = "agent"
    RULES = "rules"


class LLMError(Exception):
    """The one way an LLM call fails. Callers catch it and use their rule-based result."""

    def __init__(self, reason: FailureReason) -> None:
        super().__init__(reason.message)
        self.reason = reason


class LLM:
    """Every model call in the app goes through `ask`."""

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        model: str,
        timeout: float,
        fault: FailureReason | None = None,
        client: OpenAI | None = None,
    ) -> None:
        self.model = model
        self._fault = fault
        self._client = client
        if client is None and api_key is not None:
            self._client = OpenAI(
                api_key=api_key.get_secret_value(), timeout=timeout, max_retries=1
            )

    @property
    def unavailable(self) -> FailureReason | None:
        """Why no call can succeed right now, when that is known without making one."""
        if self._fault is not None:
            return self._fault
        return FailureReason.NOT_CONFIGURED if self._client is None else None

    def ask[T: BaseModel](self, answer: type[T], *, instructions: str, prompt: str) -> T:
        """One structured request. Returns a validated `answer`, or raises `LLMError`."""
        try:
            return self._ask(answer, instructions, prompt)
        except LLMError as error:
            logger.warning("LLM call failed: %s", error.reason.value)
            raise

    def _ask[T: BaseModel](self, answer: type[T], instructions: str, prompt: str) -> T:
        if self.unavailable is not None:
            raise LLMError(self.unavailable)
        assert self._client is not None
        try:
            response = self._client.responses.parse(
                model=self.model,
                instructions=instructions,
                input=prompt,
                text_format=answer,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                store=False,
            )
        # A timeout is also a connection error, so it has to be caught first.
        except openai.APITimeoutError:
            raise LLMError(FailureReason.TIMEOUT) from None
        except openai.APIConnectionError:
            raise LLMError(FailureReason.UNREACHABLE) from None
        except openai.RateLimitError:
            raise LLMError(FailureReason.RATE_LIMITED) from None
        except openai.APIError:
            raise LLMError(FailureReason.REJECTED) from None
        except ValidationError:
            raise LLMError(FailureReason.INVALID) from None

        if response.status == "incomplete":
            raise LLMError(FailureReason.INCOMPLETE)
        # A refusal arrives inside a response that still says it completed.
        if any(
            part.type == "refusal"
            for item in response.output
            if item.type == "message"
            for part in item.content
        ):
            raise LLMError(FailureReason.REFUSED)
        if response.output_parsed is None:
            raise LLMError(FailureReason.INVALID)
        return response.output_parsed
