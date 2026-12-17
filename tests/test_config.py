import pytest

from chessmatch.config import MODELS, Usage


def test_the_two_models_are_set_to_max_effort():
    assert MODELS["fable"].model_id == "claude-fable-5-2"
    assert MODELS["astra"].model_id == "gpt-6.3-astra"
    assert {m.effort for m in MODELS.values()} == {"max"}


def test_cost_counts_every_kind_of_token():
    usage = Usage(input=1_000_000, cache_read=1_000_000, cache_write=1_000_000, output=1_000_000)
    assert MODELS["fable"].cost(usage) == pytest.approx(58.20)
    assert MODELS["astra"].cost(usage) == pytest.approx(58.40)
