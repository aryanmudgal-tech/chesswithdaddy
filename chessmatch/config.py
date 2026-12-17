"""The models that can play, and what they cost."""

from dataclasses import dataclass

DEFAULT_BUDGET = 100.0
EFFORTS = ("low", "medium", "high", "xhigh", "max")  # both providers use these names
DEFAULT_EFFORT = "high"
MAX_TRIES = 3  # bad moves allowed in one turn before the player forfeits
MAX_OUTPUT_TOKENS = 128_000  # the most either model can produce in one answer


@dataclass(frozen=True)
class Usage:
    """Tokens used by one call. `input` excludes anything cached."""

    input: int = 0
    cache_read: int = 0
    cache_write: int = 0
    output: int = 0  # includes thinking, which is billed as output
    thinking: int = 0


@dataclass(frozen=True)
class Model:
    key: str
    name: str
    provider: str
    model_id: str
    # Dollars per million tokens.
    input_price: float
    cache_read_price: float
    cache_write_price: float
    output_price: float

    def cost(self, usage: Usage) -> float:
        return (
            usage.input * self.input_price
            + usage.cache_read * self.cache_read_price
            + usage.cache_write * self.cache_write_price
            + usage.output * self.output_price
        ) / 1_000_000


MODELS = {
    "fable": Model("fable", "Fable 5.2", "anthropic", "claude-fable-5-2", 8, 0.20, 10, 40),
    "astra": Model("astra", "Astra 6.3", "openai", "gpt-6.3-astra", 8, 0.40, 10, 40),
}
