import json

import pytest

from bot.backtest import run_backtest
from bot.broker import PaperBroker
from bot.config import Config, load_config, ROOT
from bot.data import Candle, drop_unclosed, load_csv, save_csv, synthetic
from bot.risk import buy_size_quote, stop_price
from bot.runner import Runner
from bot.strategy import MovingAverageCrossover, Signal, sma

H = 3_600_000  # one hour in ms


def candles_from(closes, start=0):
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        out.append(Candle(start + i * H, prev, max(prev, c) * 1.001, min(prev, c) * 0.999, c, 1.0))
        prev = c
    return out


# ---- strategy -------------------------------------------------------------
def test_sma():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]


def test_crossover_signals():
    closes = [10] * 5 + [20] * 5 + [5] * 5
    sig = MovingAverageCrossover(2, 4).signals(closes)
    assert sig[5] == Signal.BUY
    assert Signal.SELL in sig[10:]
    assert sig.count(Signal.BUY) == 1


def test_latest_matches_full_series():
    closes = [c.close for c in synthetic(400)]
    s = MovingAverageCrossover(5, 20)
    full = s.signals(closes)
    for n in range(s.warmup, len(closes)):
        assert s.latest(closes[:n]) == full[n - 1]


def test_bad_periods():
    with pytest.raises(ValueError):
        MovingAverageCrossover(50, 20)


# ---- risk / config ----------------------------------------------------------
def test_buy_size_capped():
    cfg = Config(trade_fraction=0.5, max_order_quote=100)
    assert buy_size_quote(1000, cfg) == 100
    assert buy_size_quote(100, cfg) == 50


def test_stop_price():
    assert stop_price(100, Config(stop_loss_pct=0.05)) == pytest.approx(95)
    assert stop_price(100, Config(stop_loss_pct=0)) is None


def test_example_config_loads():
    cfg = load_config(ROOT / "config.example.yaml")
    assert cfg.base == "BTC" and cfg.quote == "USDT"


def test_config_rejects_nonsense():
    with pytest.raises(ValueError):
        Config(trade_fraction=2).validate()


# ---- data ---------------------------------------------------------------------
def test_drop_unclosed():
    cs = candles_from([1, 2, 3])
    assert len(drop_unclosed(cs, 3600, now_ms=2 * H + 10)) == 2
    assert len(drop_unclosed(cs, 3600, now_ms=3 * H)) == 3


def test_csv_roundtrip(tmp_path):
    cs = synthetic(10)
    save_csv(cs, tmp_path / "c.csv")
    assert load_csv(tmp_path / "c.csv") == cs


# ---- backtest -------------------------------------------------------------------
def test_backtest_no_lookahead_and_fees():
    cfg = Config(fast=2, slow=4, trade_fraction=1, max_order_quote=1e9, stop_loss_pct=0,
                 fee_rate=0.001, starting_cash=1000)
    closes = [10] * 6 + [12, 14, 16, 18, 20] + [8] * 6
    cs = candles_from(closes)
    res = run_backtest(cs, cfg)
    t = res.closed[0]
    buy_bar = next(i for i, c in enumerate(cs) if c.ts == t.entry_ts)
    assert t.entry_price == cs[buy_bar].open          # filled at the NEXT open
    assert res.trades and res.end_equity < 1000 * 2
    assert t.cost == pytest.approx(1000)
    assert t.amount == pytest.approx(1000 * 0.999 / t.entry_price)


def test_backtest_stop_loss_triggers():
    cfg = Config(fast=2, slow=4, trade_fraction=1, max_order_quote=1e9, stop_loss_pct=0.05,
                 fee_rate=0, starting_cash=1000)
    closes = [10] * 6 + [12, 14, 11]
    res = run_backtest(candles_from(closes), cfg)
    t = res.closed[0]
    assert t.reason == "stop-loss" and t.exit_price == pytest.approx(t.entry_price * 0.95)


def test_backtest_respects_cap():
    cfg = Config(fast=5, slow=20, max_order_quote=100, starting_cash=1000)
    res = run_backtest(synthetic(1000), cfg)
    assert all(t.cost <= 100 + 1e-9 for t in res.trades)
    assert res.max_drawdown_pct >= 0


# ---- paper broker and runner -------------------------------------------------------
def test_paper_broker_persists(tmp_path):
    cfg = Config(fee_rate=0.01, starting_cash=500)
    b = PaperBroker(cfg, tmp_path / "acct.json")
    b.buy(100, 10)
    assert b.balances() == (pytest.approx(9.9), pytest.approx(400))
    b2 = PaperBroker(cfg, tmp_path / "acct.json")
    assert b2.balances() == b.balances()
    b2.sell(9.9, 20)
    assert b2.balances()[1] == pytest.approx(400 + 9.9 * 20 * 0.99)


class FakeExchange:
    def __init__(self, closes):
        self.closes = closes
        self.n = 0  # candles visible so far

    def show(self, n):
        self.n = n

    def fetch_ticker(self, symbol):
        return {"last": self.closes[self.n - 1]}

    def fetch_ohlcv(self, symbol, timeframe, limit):
        cs = candles_from(self.closes[: self.n])[-limit:]
        return [[c.ts, c.open, c.high, c.low, c.close, c.volume] for c in cs]


def make_runner(tmp_path, closes, **cfg_kw):
    cfg = Config(fast=2, slow=4, fee_rate=0, starting_cash=1000, max_order_quote=100, **cfg_kw)
    ex = FakeExchange(closes)
    broker = PaperBroker(cfg, tmp_path / "acct.json")
    r = Runner(cfg, ex, broker, tmp_path / "state.json", tmp_path / "trades.csv")
    return r, ex, broker


def test_runner_buys_then_sells(tmp_path):
    closes = [10] * 6 + [12, 14, 16] + [6, 5, 4, 3]
    r, ex, broker = make_runner(tmp_path, closes, stop_loss_pct=0)
    results = []
    for n in range(6, len(closes) + 1):
        ex.show(n)
        results.append(r.step(now_ms=n * H))  # all shown candles are closed
    assert "bought" in results and "sold" in results
    assert results.index("bought") < results.index("sold")
    assert broker.balances()[0] == 0
    lines = (tmp_path / "trades.csv").read_text().splitlines()
    assert len(lines) == 3  # header, buy, sell


def test_runner_buy_is_capped_and_not_repeated(tmp_path):
    closes = [10] * 6 + [12, 14, 16]
    r, ex, broker = make_runner(tmp_path, closes, stop_loss_pct=0)
    for n in range(6, len(closes) + 1):
        ex.show(n)
        r.step(now_ms=n * H)
    assert broker.balances()[1] == pytest.approx(900)   # spent only the 100 cap
    assert r.step(now_ms=len(closes) * H) == "no new candle"


def test_runner_stop_loss(tmp_path):
    closes = [10] * 6 + [12, 14, 16]
    r, ex, broker = make_runner(tmp_path, closes, stop_loss_pct=0.05)
    for n in range(6, len(closes) + 1):
        ex.show(n)
        r.step(now_ms=n * H)
    entry = json.loads((tmp_path / "state.json").read_text())["entry_price"]
    assert entry
    ex.closes = closes + [entry * 0.9]
    ex.show(len(ex.closes))
    assert r.step(now_ms=len(closes) * H) == "sold"
