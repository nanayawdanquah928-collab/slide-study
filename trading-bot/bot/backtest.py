"""Replay the strategy over past candles.

A signal decided at a candle's close is filled at the next candle's open, so the
backtest never uses a price it could not have known. Fees are charged on every fill.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config
from .data import Candle
from .risk import buy_size_quote, stop_price
from .strategy import MovingAverageCrossover, Signal


@dataclass
class Trade:
    entry_ts: int
    entry_price: float
    exit_ts: int | None = None
    exit_price: float | None = None
    amount: float = 0.0
    cost: float = 0.0        # QUOTE spent, fee included
    proceeds: float = 0.0    # QUOTE received, fee taken off
    reason: str = ""

    @property
    def pnl(self) -> float:
        return self.proceeds - self.cost

    @property
    def return_pct(self) -> float:
        return self.pnl / self.cost * 100 if self.cost else 0.0


@dataclass
class Result:
    start_equity: float
    end_equity: float
    buy_hold_return_pct: float
    max_drawdown_pct: float
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)

    @property
    def return_pct(self) -> float:
        return (self.end_equity / self.start_equity - 1) * 100

    @property
    def closed(self) -> list[Trade]:
        return [t for t in self.trades if t.exit_ts is not None]

    @property
    def win_rate_pct(self) -> float:
        c = self.closed
        return sum(t.pnl > 0 for t in c) / len(c) * 100 if c else 0.0

    @property
    def avg_trade_pct(self) -> float:
        c = self.closed
        return sum(t.return_pct for t in c) / len(c) if c else 0.0

    def summary(self) -> str:
        return "\n".join([
            f"Start equity      {self.start_equity:,.2f}",
            f"End equity        {self.end_equity:,.2f}",
            f"Total return      {self.return_pct:+.2f}%",
            f"Buy & hold        {self.buy_hold_return_pct:+.2f}%  (price change over the period)",
            f"Max drawdown      {self.max_drawdown_pct:.2f}%",
            f"Closed trades     {len(self.closed)}",
            f"Win rate          {self.win_rate_pct:.1f}%",
            f"Avg trade         {self.avg_trade_pct:+.2f}%",
        ])


def run_backtest(candles: list[Candle], cfg: Config) -> Result:
    strat = MovingAverageCrossover(cfg.fast, cfg.slow)
    if len(candles) < strat.warmup + 2:
        raise ValueError(f"Need at least {strat.warmup + 2} candles, got {len(candles)}")

    closes = [c.close for c in candles]
    signals = strat.signals(closes)
    cash, coin = cfg.starting_cash, 0.0
    trades: list[Trade] = []
    open_trade: Trade | None = None
    stop: float | None = None
    equity_curve: list[float] = []
    peak, max_dd = cfg.starting_cash, 0.0
    pending: Signal = Signal.HOLD

    def sell(price: float, ts: int, reason: str) -> None:
        nonlocal cash, coin, open_trade, stop
        proceeds = coin * price * (1 - cfg.fee_rate)
        cash += proceeds
        open_trade.exit_ts, open_trade.exit_price = ts, price
        open_trade.proceeds, open_trade.reason = proceeds, reason
        coin, open_trade, stop = 0.0, None, None

    for i, c in enumerate(candles):
        # 1. Fill the order decided at the previous close, at this candle's open.
        if pending == Signal.BUY and open_trade is None:
            spend = buy_size_quote(cash, cfg)
            if spend > 0:
                amount = spend * (1 - cfg.fee_rate) / c.open
                cash -= spend
                coin += amount
                open_trade = Trade(c.ts, c.open, amount=amount, cost=spend)
                trades.append(open_trade)
                stop = stop_price(c.open, cfg)
        elif pending == Signal.SELL and open_trade is not None:
            sell(c.open, c.ts, "signal")
        pending = Signal.HOLD

        # 2. Stop-loss inside this candle. If the price gapped below the stop, fill at the open.
        if open_trade is not None and stop is not None and c.low <= stop:
            sell(min(c.open, stop), c.ts, "stop-loss")

        # 3. Decide at the close; act on the next candle.
        pending = signals[i]

        equity = cash + coin * c.close
        equity_curve.append(equity)
        peak = max(peak, equity)
        max_dd = max(max_dd, (peak - equity) / peak * 100)

    return Result(
        start_equity=cfg.starting_cash,
        end_equity=equity_curve[-1],
        buy_hold_return_pct=(candles[-1].close / candles[0].open - 1) * 100,
        max_drawdown_pct=max_dd,
        trades=trades,
        equity_curve=equity_curve,
    )
