"""Where orders go: a simulated paper account, or a real exchange account."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .config import Config

log = logging.getLogger("bot")


class Broker:
    def balances(self) -> tuple[float, float]:
        """(BASE free, QUOTE free), e.g. (BTC, USDT)."""
        raise NotImplementedError

    def buy(self, quote_amount: float, price: float) -> dict:
        raise NotImplementedError

    def sell(self, base_amount: float, price: float) -> dict:
        raise NotImplementedError

    def min_order_quote(self, price: float) -> float:
        """Smallest order the venue accepts, in QUOTE currency."""
        return 1.0


class PaperBroker(Broker):
    """Fake-money account. Fills at the given price, minus the fee. Saved to a JSON file."""

    def __init__(self, cfg: Config, path: Path):
        self.cfg = cfg
        self.path = path
        if path.exists():
            s = json.loads(path.read_text())
            self.base, self.quote = float(s["base"]), float(s["quote"])
        else:
            self.base, self.quote = 0.0, cfg.starting_cash
            self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"base": self.base, "quote": self.quote}, indent=2))

    def balances(self) -> tuple[float, float]:
        return self.base, self.quote

    def buy(self, quote_amount: float, price: float) -> dict:
        quote_amount = min(quote_amount, self.quote)
        amount = quote_amount * (1 - self.cfg.fee_rate) / price
        self.quote -= quote_amount
        self.base += amount
        self._save()
        return {"side": "buy", "amount": amount, "price": price, "cost": quote_amount}

    def sell(self, base_amount: float, price: float) -> dict:
        base_amount = min(base_amount, self.base)
        proceeds = base_amount * price * (1 - self.cfg.fee_rate)
        self.base -= base_amount
        self.quote += proceeds
        self._save()
        return {"side": "sell", "amount": base_amount, "price": price, "cost": proceeds}


class LiveBroker(Broker):
    """Real orders on a real exchange account, through ccxt. Market orders only."""

    def __init__(self, cfg: Config, exchange):
        self.cfg = cfg
        self.ex = exchange
        self.ex.load_markets()
        if cfg.symbol not in self.ex.markets:
            raise ValueError(f"{cfg.exchange} has no market {cfg.symbol}")
        self.market = self.ex.markets[cfg.symbol]

    def balances(self) -> tuple[float, float]:
        free = self.ex.fetch_balance().get("free", {})
        return float(free.get(self.cfg.base) or 0), float(free.get(self.cfg.quote) or 0)

    def min_order_quote(self, price: float) -> float:
        limits = self.market.get("limits", {})
        min_cost = (limits.get("cost") or {}).get("min") or 0
        min_amount = (limits.get("amount") or {}).get("min") or 0
        return max(float(min_cost), float(min_amount) * price, 1.0)

    def buy(self, quote_amount: float, price: float) -> dict:
        # Last line of defence: never spend more than the configured cap.
        quote_amount = min(quote_amount, self.cfg.max_order_quote)
        if self.ex.has.get("createMarketBuyOrderWithCost"):
            cost = float(self.ex.cost_to_precision(self.cfg.symbol, quote_amount))
            order = self.ex.create_market_buy_order_with_cost(self.cfg.symbol, cost)
        else:
            amount = float(self.ex.amount_to_precision(self.cfg.symbol, quote_amount / price))
            order = self.ex.create_market_order(self.cfg.symbol, "buy", amount)
        return self._describe(order, "buy")

    def sell(self, base_amount: float, price: float) -> dict:
        amount = float(self.ex.amount_to_precision(self.cfg.symbol, base_amount))
        order = self.ex.create_market_order(self.cfg.symbol, "sell", amount)
        return self._describe(order, "sell")

    def _describe(self, order: dict, side: str) -> dict:
        return {
            "side": side,
            "id": order.get("id"),
            "amount": order.get("filled") or order.get("amount"),
            "price": order.get("average") or order.get("price"),
            "cost": order.get("cost"),
        }
