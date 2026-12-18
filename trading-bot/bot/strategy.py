"""Moving-average crossover strategy.

BUY  when the fast average crosses above the slow average.
SELL when the fast average crosses below the slow average.
Only closed candles are used, so a signal never depends on a candle still forming.
"""
from __future__ import annotations

from enum import Enum


class Signal(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


def sma(values: list[float], period: int) -> list[float | None]:
    """Simple moving average; None until there are `period` values."""
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, v in enumerate(values):
        total += v
        if i >= period:
            total -= values[i - period]
        if i >= period - 1:
            out[i] = total / period
    return out


class MovingAverageCrossover:
    def __init__(self, fast: int, slow: int):
        if not (1 <= fast < slow):
            raise ValueError("fast must be at least 1 and smaller than slow")
        self.fast = fast
        self.slow = slow

    @property
    def warmup(self) -> int:
        """Candles needed before the first signal can appear."""
        return self.slow + 1

    def signals(self, closes: list[float]) -> list[Signal]:
        """One signal per candle, decided at that candle's close."""
        f = sma(closes, self.fast)
        s = sma(closes, self.slow)
        out = [Signal.HOLD] * len(closes)
        for i in range(1, len(closes)):
            if None in (f[i], s[i], f[i - 1], s[i - 1]):
                continue
            if f[i - 1] <= s[i - 1] and f[i] > s[i]:
                out[i] = Signal.BUY
            elif f[i - 1] >= s[i - 1] and f[i] < s[i]:
                out[i] = Signal.SELL
        return out

    def latest(self, closes: list[float]) -> Signal:
        if len(closes) < self.warmup:
            return Signal.HOLD
        return self.signals(closes[-(self.warmup + 1):])[-1]

    def trend_is_up(self, closes: list[float]) -> bool:
        """True when the fast average is above the slow one on the last candle."""
        if len(closes) < self.slow:
            return False
        return sum(closes[-self.fast:]) / self.fast > sum(closes[-self.slow:]) / self.slow
