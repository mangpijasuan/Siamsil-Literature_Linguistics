from __future__ import annotations

from .schemas import MICRO, ControlUnavailable, PriceCard, TokenUsage


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


class PriceBook:
    """Price cards by (provider, model). An unknown model has no price and is refused (fail closed)."""

    def __init__(self, cards: list[PriceCard]) -> None:
        self._cards = {(c.provider, c.model): c for c in cards}

    def card(self, provider: str, model: str) -> PriceCard:
        try:
            return self._cards[(provider, model)]
        except KeyError:
            raise ControlUnavailable(f"no price card for {provider}/{model}; the call is refused") from None

    def cost(self, provider: str, model: str, usage: TokenUsage) -> int:
        """Cost in micro-USD, rounded up so a cap is never undercounted."""
        card = self.card(provider, model)
        return (_ceil_div(usage.input_tokens * card.input_micro_usd_per_million_tokens, MICRO)
                + _ceil_div(usage.output_tokens * card.output_micro_usd_per_million_tokens, MICRO))
