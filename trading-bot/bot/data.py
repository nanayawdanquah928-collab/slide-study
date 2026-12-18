"""Price data: download candles from an exchange, cache them as CSV, or make synthetic ones."""
from __future__ import annotations

import csv
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Candle:
    ts: int        # open time, milliseconds since epoch (UTC)
    open: float
    high: float
    low: float
    close: float
    volume: float


def make_exchange(exchange_id: str, *, api_key: str = "", secret: str = "",
                  password: str = "", sandbox: bool = False):
    import ccxt  # imported here so backtests from CSV work without network setup

    if not hasattr(ccxt, exchange_id):
        raise ValueError(f"Unknown exchange {exchange_id!r}; see ccxt.exchanges for the list")
    params = {"enableRateLimit": True}
    if api_key:
        params.update(apiKey=api_key, secret=secret)
        if password:
            params["password"] = password
    ex = getattr(ccxt, exchange_id)(params)
    if sandbox:
        ex.set_sandbox_mode(True)  # raises if the exchange has no testnet
    return ex


def fetch_recent(exchange, symbol: str, timeframe: str, limit: int) -> list[Candle]:
    rows = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    return [Candle(int(r[0]), *map(float, r[1:6])) for r in rows]


def fetch_history(exchange, symbol: str, timeframe: str, days: int,
                  tf_seconds: int) -> list[Candle]:
    """Download `days` of candles, page by page."""
    since = exchange.milliseconds() - days * 86_400_000
    out: dict[int, Candle] = {}
    while True:
        rows = exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=1000)
        if not rows:
            break
        for r in rows:
            out[int(r[0])] = Candle(int(r[0]), *map(float, r[1:6]))
        last = int(rows[-1][0])
        if last <= since:
            break
        since = last + tf_seconds * 1000
        if since > exchange.milliseconds():
            break
    return [out[k] for k in sorted(out)]


def drop_unclosed(candles: list[Candle], tf_seconds: int, now_ms: int | None = None) -> list[Candle]:
    """Remove the last candle if it is still forming."""
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    if candles and candles[-1].ts + tf_seconds * 1000 > now_ms:
        return candles[:-1]
    return candles


def save_csv(candles: list[Candle], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for c in candles:
            w.writerow([c.ts, c.open, c.high, c.low, c.close, c.volume])


def load_csv(path: str | Path) -> list[Candle]:
    with Path(path).open(newline="") as f:
        rows = list(csv.DictReader(f))
    return [Candle(int(float(r["timestamp"])), float(r["open"]), float(r["high"]),
                   float(r["low"]), float(r["close"]), float(r["volume"])) for r in rows]


def synthetic(n: int = 2000, start_price: float = 30_000.0, tf_seconds: int = 3600,
              seed: int = 7) -> list[Candle]:
    """Random-walk prices with slow trends, for trying the bot offline. Not real data."""
    rng = random.Random(seed)
    price = start_price
    ts = 1_700_000_000_000
    out = []
    for i in range(n):
        drift = 0.0006 * math.sin(i / 150)
        o = price
        c = max(1.0, o * (1 + drift + rng.gauss(0, 0.01)))
        h = max(o, c) * (1 + abs(rng.gauss(0, 0.004)))
        l = min(o, c) * (1 - abs(rng.gauss(0, 0.004)))
        out.append(Candle(ts, o, h, l, c, rng.uniform(10, 100)))
        price = c
        ts += tf_seconds * 1000
    return out
