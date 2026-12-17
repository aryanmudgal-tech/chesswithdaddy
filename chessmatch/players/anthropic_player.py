"""Plays using a Claude model."""

import anthropic
import httpx2

from chessmatch.config import MAX_OUTPUT_TOKENS, Model, Usage
from chessmatch.players.base import Answer, PlayerError, Turn, read_answer
from chessmatch.prompts import ANSWER_SCHEMA


class AnthropicPlayer:
    def __init__(self, model: Model, effort: str, client: anthropic.Anthropic | None = None):
        self.model = model
        self.effort = effort
        self.client = client or anthropic.Anthropic()

    def ask(self, turn: Turn, on_thinking) -> Answer:
        started = False
        try:
            # No fallback model is set on purpose: if this model refuses, another
            # one must not quietly play its move.
            with self.client.messages.stream(
                model=self.model.model_id,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=turn.system,
                messages=[{"role": "user", "content": turn.prompt}],
                thinking={"type": "adaptive", "display": "summarized"},
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
                },
            ) as stream:
                started = True
                for event in stream:
                    if event.type == "thinking":
                        on_thinking(event.thinking)
                message = stream.get_final_message()
        except (anthropic.APIError, httpx2.TransportError) as error:
            raise _explain(error, started) from error

        usage = _usage(message.usage)
        if message.stop_reason == "refusal":
            raise PlayerError("The model refused to answer.", retry=True, usage=usage)
        if message.stop_reason == "max_tokens":
            raise PlayerError("The model ran out of room before giving a move.", retry=True, usage=usage)
        return read_answer("".join(b.text for b in message.content if b.type == "text"), usage)

    def check(self) -> None:
        try:
            self.client.models.retrieve(self.model.model_id)
        except (anthropic.APIError, httpx2.TransportError) as error:
            raise _explain(error, started=False) from error


def _usage(usage) -> Usage:
    details = usage.output_tokens_details
    return Usage(
        input=usage.input_tokens,
        cache_read=usage.cache_read_input_tokens or 0,
        cache_write=usage.cache_creation_input_tokens or 0,
        output=usage.output_tokens,
        thinking=(details.thinking_tokens or 0) if details else 0,
    )


def _explain(error: Exception, started: bool) -> PlayerError:
    usage = None if started else Usage()
    if isinstance(error, anthropic.AuthenticationError):
        return PlayerError("Anthropic rejected the API key. Check ANTHROPIC_API_KEY in .env.", retry=False)
    if isinstance(error, anthropic.APIStatusError):
        # An error partway through an answer arrives with status 200.
        status = error.status_code
        retry = started or status in (408, 409, 429) or status >= 500
        return PlayerError(f"Anthropic error: {error.message}", retry=retry, usage=usage)
    return PlayerError(f"Lost the connection to Anthropic: {error}", retry=True, usage=usage)
