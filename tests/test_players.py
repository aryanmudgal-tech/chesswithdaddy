"""Runs the real SDKs against made-up provider replies. Nothing leaves this machine."""

import json

import anthropic
import chess
import httpx2
import openai
import pytest

from chessmatch.config import MODELS, Usage
from chessmatch.players.anthropic_player import AnthropicPlayer
from chessmatch.players.base import PlayerError, Turn, read_answer
from chessmatch.players.openai_player import OpenAIPlayer

TURN = Turn("the rules", "the position", chess.Board())
GOOD = json.dumps({"move": "e4", "comment": "Takes the centre.", "plan": "Develop."})


class Provider:
    """Hands out replies in order and remembers what was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, request):
        self.requests.append(json.loads(request.content) if request.content else {})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def http(self):
        return httpx2.Client(transport=httpx2.MockTransport(self))


class Dropped(httpx2.SyncByteStream):
    """A reply whose connection dies partway through."""

    def __init__(self, start):
        self.start = start

    def __iter__(self):
        yield self.start
        raise httpx2.ReadError("connection reset")


def events(*items):
    return "".join(f"event: {i['type']}\ndata: {json.dumps(i)}\n\n" for i in items).encode()


def stream(*items):
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=events(*items))


def error(status, kind, message, **extra):
    return httpx2.Response(status, json={"error": {"type": kind, "message": message, **extra}})


# Claude


def claude(*replies):
    provider = Provider(*replies)
    client = anthropic.Anthropic(api_key="test", http_client=provider.http(), max_retries=0)
    return AnthropicPlayer(MODELS["fable"], "high", client), provider


CLAUDE_START = {
    "type": "message_start",
    "message": {
        "id": "m", "type": "message", "role": "assistant", "model": "claude-fable-5-2", "content": [],
        "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 700, "output_tokens": 1},
    },
}


def claude_reply(text=GOOD, stop="end_turn"):
    return stream(
        CLAUDE_START,
        {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": "Centre first."}},
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": text}},
        {"type": "content_block_stop", "index": 1},
        {
            "type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 9000, "output_tokens_details": {"thinking_tokens": 8900}},
        },
        {"type": "message_stop"},
    )


def test_claude_plays_a_move():
    player, provider = claude(claude_reply())
    heard = []
    answer = player.ask(TURN, heard.append)
    assert (answer.move, answer.comment, answer.plan) == ("e4", "Takes the centre.", "Develop.")
    assert answer.usage == Usage(input=700, output=9000, thinking=8900)
    assert heard == ["Centre first."]

    sent = provider.requests[0]
    assert sent["model"] == "claude-fable-5-2"
    assert sent["output_config"]["effort"] == "high"
    assert sent["max_tokens"] == 128_000
    assert "fallbacks" not in sent


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_claude_not_answering_is_a_failure_with_a_known_cost(stop):
    player, _ = claude(claude_reply("", stop))
    with pytest.raises(PlayerError) as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry
    assert caught.value.usage.output == 9000


def test_claude_losing_the_connection_midway_has_an_unknown_cost():
    reply = httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Dropped(events(CLAUDE_START)))
    player, _ = claude(reply)
    with pytest.raises(PlayerError) as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry
    assert caught.value.usage is None


def test_claude_overloaded_midway_is_retried():
    player, _ = claude(stream(CLAUDE_START, {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}))
    with pytest.raises(PlayerError) as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry
    assert caught.value.usage is None


# OpenAI


def astra(*replies):
    provider = Provider(*replies)
    client = openai.OpenAI(api_key="test", http_client=provider.http(), max_retries=0)
    return OpenAIPlayer(MODELS["astra"], "high", client), provider


def astra_reply(status="completed", content=None, **extra):
    content = content or {"type": "output_text", "text": GOOD, "annotations": []}
    response = {
        "id": "r", "object": "response", "created_at": 0, "model": "gpt-6.3-astra", "status": status,
        "output": [{"type": "message", "id": "o", "role": "assistant", "status": "completed", "content": [content]}],
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        "usage": {
            "input_tokens": 700, "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 50},
            "output_tokens": 9000, "output_tokens_details": {"reasoning_tokens": 8900}, "total_tokens": 9700,
        },
        **extra,
    }
    return stream(
        {"type": "response.reasoning_summary_text.delta", "item_id": "i", "output_index": 0, "summary_index": 0,
         "delta": "Centre first.", "sequence_number": 1},
        {"type": f"response.{status}", "response": response, "sequence_number": 2},
    )


def test_astra_plays_a_move():
    player, provider = astra(astra_reply())
    heard = []
    answer = player.ask(TURN, heard.append)
    assert (answer.move, answer.comment, answer.plan) == ("e4", "Takes the centre.", "Develop.")
    assert answer.usage == Usage(input=550, cache_read=100, cache_write=50, output=9000, thinking=8900)
    assert heard == ["Centre first."]

    sent = provider.requests[0]
    assert sent["model"] == "gpt-6.3-astra"
    assert sent["reasoning"] == {"effort": "high", "summary": "auto"}
    assert sent["max_output_tokens"] == 128_000


def test_both_players_are_told_exactly_the_same_thing():
    fable, fable_provider = claude(claude_reply())
    other, astra_provider = astra(astra_reply())
    fable.ask(TURN, lambda _: None)
    other.ask(TURN, lambda _: None)
    to_fable, to_astra = fable_provider.requests[0], astra_provider.requests[0]
    assert to_fable["system"] == to_astra["instructions"]
    assert to_fable["messages"][0]["content"] == to_astra["input"]
    assert to_fable["output_config"]["format"]["schema"] == to_astra["text"]["format"]["schema"]


def test_astra_still_plays_when_the_account_cannot_see_summaries():
    denied = error(400, "invalid_request_error", "Your organization must be verified to generate reasoning summaries.",
                   param="reasoning.summary", code="unsupported_value")
    player, provider = astra(denied, astra_reply(), astra_reply())
    assert player.ask(TURN, lambda _: None).move == "e4"
    assert player.ask(TURN, lambda _: None).move == "e4"
    assert ["summary" in r["reasoning"] for r in provider.requests] == [True, False, False]


def test_astra_running_out_of_room_is_a_failure_with_a_known_cost():
    player, _ = astra(astra_reply("incomplete", incomplete_details={"reason": "max_output_tokens"}))
    with pytest.raises(PlayerError, match="ran out of room") as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry
    assert caught.value.usage.output == 9000


def test_astra_refusing_is_a_failure():
    player, _ = astra(astra_reply(content={"type": "refusal", "refusal": "No."}))
    with pytest.raises(PlayerError, match="refused"):
        player.ask(TURN, lambda _: None)


def test_astra_losing_the_connection_midway_has_an_unknown_cost():
    reply = httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Dropped(b""))
    player, _ = astra(reply)
    with pytest.raises(PlayerError) as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry
    assert caught.value.usage is None


def test_astra_out_of_credit_is_not_retried():
    player, _ = astra(error(429, "insufficient_quota", "You exceeded your quota.", code="insufficient_quota"))
    with pytest.raises(PlayerError, match="out of credit") as caught:
        player.ask(TURN, lambda _: None)
    assert not caught.value.retry


# Both


@pytest.mark.parametrize("make", [claude, astra])
@pytest.mark.parametrize(
    ("status", "retry"), [(400, False), (401, False), (404, False), (429, True), (500, True), (529, True)]
)
def test_which_errors_are_worth_retrying(make, status, retry):
    player, _ = make(error(status, "some_error", "Something went wrong."))
    with pytest.raises(PlayerError) as caught:
        player.ask(TURN, lambda _: None)
    assert caught.value.retry is retry
    assert caught.value.usage == Usage()


@pytest.mark.parametrize("make", [claude, astra])
def test_check_reports_a_bad_key(make):
    player, _ = make(error(401, "authentication_error", "invalid key"))
    with pytest.raises(PlayerError, match="API_KEY in .env"):
        player.check()


def test_an_unreadable_answer_becomes_a_bad_move_not_a_crash():
    assert read_answer("I play e4", Usage()).move == "I play e4"
    assert read_answer('["e4"]', Usage()).move == '["e4"]'
