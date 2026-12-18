"""Load and validate settings from config.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

TIMEFRAME_SECONDS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "12h": 43200,
    "1d": 86400, "1w": 604800,
}


@dataclass
class Config:
    exchange: str = "binance"
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    fast: int = 20
    slow: int = 50
    trade_fraction: float = 0.95
    max_order_quote: float = 100.0
    stop_loss_pct: float = 0.05
    fee_rate: float = 0.001
    starting_cash: float = 1000.0
    sandbox: bool = True
    extra: dict = field(default_factory=dict)

    @property
    def base(self) -> str:
        return self.symbol.split("/")[0]

    @property
    def quote(self) -> str:
        return self.symbol.split("/")[1].split(":")[0]

    @property
    def timeframe_seconds(self) -> int:
        return TIMEFRAME_SECONDS[self.timeframe]

    def validate(self) -> None:
        if "/" not in self.symbol:
            raise ValueError(f"symbol must look like BASE/QUOTE, got {self.symbol!r}")
        if self.timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"timeframe must be one of {sorted(TIMEFRAME_SECONDS)}")
        if not (1 <= self.fast < self.slow):
            raise ValueError("strategy.fast must be at least 1 and smaller than strategy.slow")
        if not (0 < self.trade_fraction <= 1):
            raise ValueError("risk.trade_fraction must be above 0 and at most 1")
        if self.max_order_quote <= 0:
            raise ValueError("risk.max_order_quote must be above 0")
        if not (0 <= self.stop_loss_pct < 1):
            raise ValueError("risk.stop_loss_pct must be from 0 up to (not including) 1")
        if not (0 <= self.fee_rate < 0.1):
            raise ValueError("fee_rate looks wrong; 0.001 means 0.1%")
        if self.starting_cash <= 0:
            raise ValueError("paper.starting_cash must be above 0")


def load_config(path: str | Path | None = None) -> Config:
    if path is None:
        path = ROOT / "config.yaml"
        if not path.exists():
            path = ROOT / "config.example.yaml"
    raw = yaml.safe_load(Path(path).read_text()) or {}
    strat = raw.get("strategy", {}) or {}
    risk = raw.get("risk", {}) or {}
    paper = raw.get("paper", {}) or {}
    live = raw.get("live", {}) or {}
    cfg = Config(
        exchange=raw.get("exchange", "binance"),
        symbol=raw.get("symbol", "BTC/USDT"),
        timeframe=raw.get("timeframe", "1h"),
        fast=int(strat.get("fast", 20)),
        slow=int(strat.get("slow", 50)),
        trade_fraction=float(risk.get("trade_fraction", 0.95)),
        max_order_quote=float(risk.get("max_order_quote", 100)),
        stop_loss_pct=float(risk.get("stop_loss_pct", 0.05)),
        fee_rate=float(raw.get("fee_rate", 0.001)),
        starting_cash=float(paper.get("starting_cash", 1000)),
        sandbox=bool(live.get("sandbox", True)),
    )
    cfg.validate()
    return cfg
