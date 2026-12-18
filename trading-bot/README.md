# Crypto trading bot

A small, readable crypto trading bot in Python. It trades one market (for example BTC/USDT) with a **moving-average crossover**:

- **Buy** when the 20-candle average price rises above the 50-candle average.
- **Sell** when it falls back below, or when the price drops 5% below what you paid (stop-loss).

It has three modes:

| Mode | Money | Needs API keys |
|---|---|---|
| `backtest` | none: replays past prices | no |
| `paper` | fake money, real live prices | no |
| `live` | real orders on your exchange account | yes, and a safety switch |

Exchanges are reached through [ccxt](https://github.com/ccxt/ccxt), so Binance, Kraken, Coinbase, Bybit, OKX and about 100 others work by changing one line.

> **Warning.** Trading bots lose money as easily as they make it. A moving-average crossover is a simple, well-known strategy, not an edge. Backtest it, then paper-trade it for weeks, before risking money you can afford to lose. Nothing here is financial advice.

## Setup

Needs Python 3.10 or newer.

```bash
cd trading-bot
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
```

Edit `config.yaml` to choose the exchange, market, candle size and risk limits. Every setting is explained in the file.

> Binance does not serve some countries (including the US). If downloads fail, set `exchange:` to `kraken`, `coinbase`, `binanceus` or another exchange that serves you, and a `symbol:` it lists (for example `BTC/USD` on Kraken).

## 1. Backtest

```bash
python -m bot backtest                 # last 180 days, downloaded and cached in data/
python -m bot backtest --days 365 --trades
python -m bot backtest --synthetic     # made-up prices, works offline
python -m bot backtest --csv my.csv    # your own candles: timestamp,open,high,low,close,volume
```

It prints total return, buy-and-hold return for comparison, maximum drawdown, win rate and average trade. Signals are decided at a candle's close and filled at the next candle's open, with fees, so results do not peek into the future.

Note that the backtest uses the same `max_order_quote` cap as live trading: with 1000 starting cash and a 100 cap, only 100 is ever at risk, so the total return looks small. Look at **Avg trade** to judge the strategy, or raise the cap for a backtest.

Try other `fast`/`slow` values in `config.yaml`, but be careful: settings tuned until the past looks great usually do worse on the future.

## 2. Paper trade

```bash
python -m bot paper
python -m bot paper --reset            # start the fake account over
```

Runs until you press Ctrl+C. It checks prices every 30 seconds, acts once per closed candle, and checks the stop-loss on every check. The fake account is saved in `state/`, so stopping and restarting keeps its balance. Trades go to `logs/paper_trades.csv`, everything else to `logs/bot.log`.

## 3. Live trading (real orders)

Live trading is **off** until you do all of the following:

1. Create an API key on your exchange with **trading** permission and **no withdrawal** permission. Restrict it to your IP address if the exchange allows.
2. `cp .env.example .env` and put the key and secret in `.env`. `.env` is ignored by git; never commit it or share it.
3. Set `LIVE_TRADING=yes` in `.env`.
4. Run `python -m bot live` and type `start` when asked.

`config.yaml` has `live.sandbox: true` by default, which uses the exchange's **testnet** with test funds. Testnets need their own keys (for Binance: testnet.binance.vision). Some exchanges have no testnet; the bot then stops with a message. When you are ready for real money, set `sandbox: false`.

Check your keys and balance first with:

```bash
python -m bot balance
```

Safety limits in live mode:

- Each buy spends at most `risk.max_order_quote` (100 USDT by default), checked again just before the order is sent.
- One position at a time, spot only: no leverage, no shorting.
- Market orders only. Orders below the exchange's minimum are skipped.
- A candle is marked as handled before the order is sent, so a network error can never cause a duplicate order; at worst a signal is missed.
- Errors are logged and the bot keeps running. Stop it with Ctrl+C. Open positions stay open when it stops.

Run it on an always-on machine (a small VPS or a Raspberry Pi), for example inside `tmux` or as a `systemd` service.

## Files

```
bot/config.py     settings and validation
bot/strategy.py   moving averages and crossover signals
bot/risk.py       order size and stop-loss
bot/data.py       candles from the exchange, CSV cache, synthetic data
bot/backtest.py   historical replay and statistics
bot/broker.py     PaperBroker (fake money) and LiveBroker (ccxt orders)
bot/runner.py     the trading loop for paper and live
bot/__main__.py   command line
tests/            pytest suite: python -m pytest
```

To try your own strategy, write a class with the same `warmup`, `signals()` and `latest()` methods as `MovingAverageCrossover` and use it in `backtest.py` and `runner.py`.
