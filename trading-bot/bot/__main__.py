"""Command line: python -m bot {backtest,paper,live,balance}"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .config import ROOT, load_config

log = logging.getLogger("bot")


def setup_logging(verbose: bool) -> None:
    (ROOT / "logs").mkdir(exist_ok=True)
    fmt = "%(asctime)s %(levelname)-7s %(message)s"
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO, format=fmt,
        handlers=[logging.StreamHandler(), logging.FileHandler(ROOT / "logs" / "bot.log")])
    for noisy in ("ccxt", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass


def cmd_backtest(args, cfg) -> int:
    from .backtest import run_backtest
    from .data import fetch_history, load_csv, make_exchange, save_csv, synthetic

    if args.synthetic:
        candles = synthetic(tf_seconds=cfg.timeframe_seconds)
        print("Using SYNTHETIC random prices (not real market data).\n")
    elif args.csv:
        candles = load_csv(args.csv)
    else:
        cache = ROOT / "data" / f"{cfg.exchange}_{cfg.symbol.replace('/', '-')}_{cfg.timeframe}_{args.days}d.csv"
        if cache.exists() and not args.refresh:
            candles = load_csv(cache)
        else:
            print(f"Downloading {args.days} days of {cfg.symbol} {cfg.timeframe} candles from {cfg.exchange}...")
            ex = make_exchange(cfg.exchange)
            candles = fetch_history(ex, cfg.symbol, cfg.timeframe, args.days, cfg.timeframe_seconds)
            save_csv(candles, cache)
    res = run_backtest(candles, cfg)
    print(f"{cfg.symbol} {cfg.timeframe}, MA {cfg.fast}/{cfg.slow}, {len(candles)} candles\n")
    print(res.summary())
    if args.trades:
        print("\nTrades:")
        for t in res.trades:
            if t.exit_price is None:
                print(f"  entry {t.entry_price:,.2f} -> still open at the end")
            else:
                print(f"  entry {t.entry_price:,.2f} -> exit {t.exit_price:,.2f}  "
                      f"{t.return_pct:+.2f}%  {t.reason}")
    return 0


def cmd_paper(args, cfg) -> int:
    from .broker import PaperBroker
    from .data import make_exchange
    from .runner import Runner

    ex = make_exchange(cfg.exchange)  # public prices only, no keys
    state_dir = ROOT / "state"
    if args.reset:
        for p in (state_dir / "paper_account.json", state_dir / "paper_state.json"):
            p.unlink(missing_ok=True)
    broker = PaperBroker(cfg, state_dir / "paper_account.json")
    base, quote = broker.balances()
    log.info("PAPER mode, fake money: %.8f %s, %.2f %s", base, cfg.base, quote, cfg.quote)
    Runner(cfg, ex, broker, state_dir / "paper_state.json", ROOT / "logs" / "paper_trades.csv",
           poll_seconds=args.poll).run_forever()
    return 0


def _live_exchange(cfg):
    from .data import make_exchange

    key = os.getenv("EXCHANGE_API_KEY", "")
    secret = os.getenv("EXCHANGE_API_SECRET", "")
    if not key or not secret:
        sys.exit("Set EXCHANGE_API_KEY and EXCHANGE_API_SECRET in .env first (see .env.example).")
    return make_exchange(cfg.exchange, api_key=key, secret=secret,
                         password=os.getenv("EXCHANGE_API_PASSWORD", ""), sandbox=cfg.sandbox)


def cmd_balance(args, cfg) -> int:
    from .broker import LiveBroker

    broker = LiveBroker(cfg, _live_exchange(cfg))
    base, quote = broker.balances()
    where = "TESTNET" if cfg.sandbox else "REAL account"
    print(f"{cfg.exchange} {where}: {base:.8f} {cfg.base} free, {quote:.2f} {cfg.quote} free")
    return 0


def cmd_live(args, cfg) -> int:
    from .broker import LiveBroker
    from .runner import Runner

    if os.getenv("LIVE_TRADING", "").strip().lower() != "yes":
        sys.exit("Live trading is off. To switch it on, set LIVE_TRADING=yes in .env.")
    where = "the exchange TESTNET (test funds)" if cfg.sandbox else "your REAL account with REAL money"
    print(f"\nLIVE trading {cfg.symbol} on {cfg.exchange}, using {where}.")
    stop = f"{cfg.stop_loss_pct:.0%} below entry" if cfg.stop_loss_pct else "off"
    print(f"Each buy spends {cfg.trade_fraction:.0%} of your free {cfg.quote}, "
          f"capped at {cfg.max_order_quote:g} {cfg.quote}. Stop-loss: {stop}.")
    print("Trading bots can and do lose money. Nothing here is financial advice.\n")
    ex = _live_exchange(cfg)  # checks the keys are set before asking
    if not args.yes:
        if input('Type "start" to begin: ').strip().lower() != "start":
            print("Not started.")
            return 1
    broker = LiveBroker(cfg, ex)
    tag = "testnet" if cfg.sandbox else "live"
    Runner(cfg, ex, broker, ROOT / "state" / f"{tag}_state.json", ROOT / "logs" / f"{tag}_trades.csv",
           poll_seconds=args.poll).run_forever()
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m bot", description="Moving-average crossover crypto bot")
    p.add_argument("--config", help="path to a config file (default: config.yaml)")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backtest", help="test the strategy on past prices")
    b.add_argument("--days", type=int, default=180, help="days of history to download (default 180)")
    b.add_argument("--csv", help="use candles from this CSV file instead of downloading")
    b.add_argument("--synthetic", action="store_true", help="use made-up prices (works offline)")
    b.add_argument("--refresh", action="store_true", help="download again even if cached")
    b.add_argument("--trades", action="store_true", help="list every trade")

    pp = sub.add_parser("paper", help="trade live prices with fake money")
    pp.add_argument("--poll", type=int, default=30, help="seconds between checks (default 30)")
    pp.add_argument("--reset", action="store_true", help="start the paper account over")

    lv = sub.add_parser("live", help="place real orders (needs API keys and LIVE_TRADING=yes)")
    lv.add_argument("--poll", type=int, default=30, help="seconds between checks (default 30)")
    lv.add_argument("--yes", action="store_true", help="skip the typed confirmation")

    sub.add_parser("balance", help="show your exchange balances (needs API keys)")

    args = p.parse_args(argv)
    load_env()
    setup_logging(args.verbose)
    cfg = load_config(args.config)
    try:
        return {"backtest": cmd_backtest, "paper": cmd_paper, "live": cmd_live,
                "balance": cmd_balance}[args.cmd](args, cfg)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    except Exception as e:
        import ccxt
        if isinstance(e, ccxt.NetworkError):
            sys.exit(f"Could not reach {cfg.exchange}: {e}\nCheck your internet connection, "
                     "or try another exchange in config.yaml (some block certain countries).")
        if isinstance(e, ccxt.AuthenticationError):
            sys.exit(f"{cfg.exchange} rejected your API keys: {e}")
        if isinstance(e, ccxt.NotSupported):
            sys.exit(f"{cfg.exchange} does not support this: {e}\n"
                     "If it is about sandbox mode, this exchange has no testnet; see the README.")
        raise


if __name__ == "__main__":
    sys.exit(main())
