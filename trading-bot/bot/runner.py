"""The trading loop for paper and live modes."""
from __future__ import annotations

import csv
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from .broker import Broker
from .config import Config
from .data import drop_unclosed, fetch_recent
from .risk import buy_size_quote, stop_price
from .strategy import MovingAverageCrossover, Signal

log = logging.getLogger("bot")


class Runner:
    def __init__(self, cfg: Config, exchange, broker: Broker, state_path: Path,
                 trades_path: Path, poll_seconds: int = 30):
        self.cfg = cfg
        self.ex = exchange
        self.broker = broker
        self.strategy = MovingAverageCrossover(cfg.fast, cfg.slow)
        self.state_path = state_path
        self.trades_path = trades_path
        self.poll_seconds = poll_seconds
        self.state = {"last_candle_ts": None, "entry_price": None}
        if state_path.exists():
            self.state.update(json.loads(state_path.read_text()))

    # ---- state and records -------------------------------------------------
    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2))

    def _record(self, fill: dict, reason: str) -> None:
        self.trades_path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.trades_path.exists()
        with self.trades_path.open("a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time_utc", "side", "amount", "price", "cost", "reason", "order_id"])
            w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), fill["side"],
                        fill.get("amount"), fill.get("price"), fill.get("cost"), reason,
                        fill.get("id", "")])

    # ---- one step ----------------------------------------------------------
    def in_position(self, price: float) -> bool:
        base, _ = self.broker.balances()
        return base * price >= self.broker.min_order_quote(price)

    def step(self, now_ms: int | None = None) -> str:
        """Check the stop-loss, then act on a new closed candle if there is one.
        Returns what happened, for logging and tests."""
        price = float(self.ex.fetch_ticker(self.cfg.symbol)["last"])
        holding = self.in_position(price)

        # Stop-loss is checked on every poll, not just once per candle.
        entry = self.state.get("entry_price")
        if holding and entry:
            stop = stop_price(entry, self.cfg)
            if stop is not None and price <= stop:
                return self._sell(price, f"stop-loss (entry {entry:.2f}, stop {stop:.2f})")

        candles = drop_unclosed(
            fetch_recent(self.ex, self.cfg.symbol, self.cfg.timeframe, self.strategy.warmup + 5),
            self.cfg.timeframe_seconds, now_ms)
        if len(candles) < self.strategy.warmup:
            return "waiting for enough candles"
        if candles[-1].ts == self.state.get("last_candle_ts"):
            return "no new candle"

        self.state["last_candle_ts"] = candles[-1].ts
        self._save_state()
        signal = self.strategy.latest([c.close for c in candles])
        log.info("New candle closed at %.2f; signal %s; holding %s", candles[-1].close,
                 signal.value, holding)

        if signal == Signal.BUY and not holding:
            _, quote = self.broker.balances()
            spend = buy_size_quote(quote, self.cfg)
            if spend < self.broker.min_order_quote(price):
                log.warning("Buy skipped: %.2f %s is below the exchange minimum", spend, self.cfg.quote)
                return "buy skipped (too small)"
            fill = self.broker.buy(spend, price)
            self.state["entry_price"] = float(fill.get("price") or price)
            self._save_state()
            self._record(fill, "crossover up")
            log.info("BUY  %s", fill)
            return "bought"
        if signal == Signal.SELL and holding:
            return self._sell(price, "crossover down")
        return "hold"

    def _sell(self, price: float, reason: str) -> str:
        base, _ = self.broker.balances()
        fill = self.broker.sell(base, price)
        self.state["entry_price"] = None
        self._save_state()
        self._record(fill, reason)
        log.info("SELL %s (%s)", fill, reason)
        return "sold"

    # ---- loop --------------------------------------------------------------
    def run_forever(self) -> None:
        log.info("Trading %s on %s, %s candles, MA %d/%d. Ctrl+C to stop.", self.cfg.symbol,
                 self.cfg.exchange, self.cfg.timeframe, self.cfg.fast, self.cfg.slow)
        while True:
            try:
                result = self.step()
                if result not in ("no new candle", "hold"):
                    log.info(result)
                base, quote = self.broker.balances()
                log.debug("Balances: %.8f %s, %.2f %s", base, self.cfg.base, quote, self.cfg.quote)
            except KeyboardInterrupt:
                raise
            except Exception as e:  # network blips, exchange errors: log and keep going
                log.error("Step failed: %s: %s", type(e).__name__, e)
            time.sleep(self.poll_seconds)
