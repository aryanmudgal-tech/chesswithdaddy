"""Plays using an OpenAI model."""

import httpx2
import openai

from chessmatch.config import MAX_OUTPUT_TOKENS, Model, Usage
from chessmatch.players.base import Answer, PlayerError, Turn, read_answer
from chessmatch.prompts import ANSWER_SCHEMA


class OpenAIPlayer:
    def __init__(self, model: Model, effort: str, client: openai.OpenAI | None = None):
        self.model = model
        self.effort = effort
        self.client = client or openai.OpenAI()
        # Some accounts must verify with OpenAI before they can see summaries.
        self.show_thinking = True

    def ask(self, turn: Turn, on_thinking) -> Answer:
        try:
            return self._ask(turn, on_thinking)
        except openai.BadRequestError as error:
            if not (self.show_thinking and "summary" in f"{error.param} {error.message}"):
                raise _explain(error, started=False) from error
            self.show_thinking = False
        try:
            return self._ask(turn, on_thinking)
        except openai.BadRequestError as error:
            raise _explain(error, started=False) from error

    def _ask(self, turn: Turn, on_thinking) -> Answer:
        reasoning = {"effort": self.effort}
        if self.show_thinking:
            reasoning["summary"] = "auto"
        started = False
        response = None
        try:
            with self.client.responses.create(
                model=self.model.model_id,
                max_output_tokens=MAX_OUTPUT_TOKENS,
                instructions=turn.system,
                input=turn.prompt,
                reasoning=reasoning,
                text={
                    "format": {
                        "type": "json_schema",
                        "name": "chess_move",
                        "schema": ANSWER_SCHEMA,
                        "strict": True,
                    }
                },
                store=False,
                stream=True,
            ) as stream:
                started = True
                for event in stream:
                    if event.type == "response.reasoning_summary_text.delta":
                        on_thinking(event.delta)
                    elif event.type == "response.reasoning_summary_part.added":
                        on_thinking("\n\n")
                    elif event.type in ("response.completed", "response.incomplete", "response.failed"):
                        response = event.response
                    elif event.type == "error":
                        raise PlayerError(f"OpenAI error: {event.message}", retry=True, usage=None)
        except openai.BadRequestError:
            raise
        except (openai.APIError, httpx2.TransportError) as error:
            raise _explain(error, started) from error

        if response is None:
            raise PlayerError("OpenAI stopped before finishing its answer.", retry=True, usage=None)
        usage = _usage(response.usage)
        if response.status == "failed":
            message = response.error.message if response.error else "unknown problem"
            raise PlayerError(f"OpenAI error: {message}", retry=True, usage=usage)
        if response.status == "incomplete":
            reason = response.incomplete_details.reason if response.incomplete_details else None
            if reason == "max_output_tokens":
                raise PlayerError("The model ran out of room before giving a move.", retry=True, usage=usage)
            raise PlayerError(f"OpenAI cut the answer short ({reason}).", retry=True, usage=usage)
        parts = [part for item in response.output if item.type == "message" for part in item.content]
        if any(part.type == "refusal" for part in parts):
            raise PlayerError("The model refused to answer.", retry=True, usage=usage)
        return read_answer("".join(part.text for part in parts if part.type == "output_text"), usage)

    def check(self) -> None:
        try:
            self.client.models.retrieve(self.model.model_id)
        except (openai.APIError, httpx2.TransportError) as error:
            raise _explain(error, started=False) from error


def _usage(usage) -> Usage | None:
    if usage is None:
        return None
    cached = usage.input_tokens_details.cached_tokens or 0
    written = usage.input_tokens_details.cache_write_tokens or 0
    return Usage(
        input=usage.input_tokens - cached - written,  # OpenAI's total includes both
        cache_read=cached,
        cache_write=written,
        output=usage.output_tokens,
        thinking=usage.output_tokens_details.reasoning_tokens or 0,
    )


def _explain(error: Exception, started: bool) -> PlayerError:
    usage = None if started else Usage()
    if isinstance(error, openai.AuthenticationError):
        return PlayerError("OpenAI rejected the API key. Check OPENAI_API_KEY in .env.", retry=False)
    if isinstance(error, openai.APIConnectionError | httpx2.TransportError):
        return PlayerError(f"Lost the connection to OpenAI: {error}", retry=True, usage=usage)
    if getattr(error, "code", None) == "insufficient_quota":
        return PlayerError("The OpenAI account is out of credit.", retry=False, usage=usage)
    status = getattr(error, "status_code", None)
    retry = started or status is None or status in (408, 409, 429) or status >= 500
    return PlayerError(f"OpenAI error: {error.message}", retry=retry, usage=usage)
