"""Order sizing and stop-loss rules, shared by backtest, paper and live modes."""
from __future__ import annotations

from .config import Config


def buy_size_quote(quote_balance: float, cfg: Config) -> float:
    """How much QUOTE currency to spend on a buy: a share of the balance, never above the cap."""
    return max(0.0, min(quote_balance * cfg.trade_fraction, cfg.max_order_quote))


def stop_price(entry_price: float, cfg: Config) -> float | None:
    if cfg.stop_loss_pct <= 0:
        return None
    return entry_price * (1 - cfg.stop_loss_pct)
