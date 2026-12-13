# BTC ORB Bot — Hyperliquid / Python

Independent Python research and paper-trading foundation for the 5-minute
Opening Range Breakout strategy.

## Baseline rules

- Market: BTC perpetual on Hyperliquid (CCXT unified symbol configured as
  `BTC/USDC:USDC`; verify the market exists in your account/CCXT version).
- Timeframe: 5 minutes.
- Timezone: `America/New_York` (DST-aware).
- Opening range: candles opening at 09:15, 09:20 and 09:25 New York time.
- ORH / ORL: highest high and lowest low across those three candles.
- Signal: first bullish close above ORH or bearish close below ORL after 09:30.
- Wick-only penetration does not qualify.
- Execution model in backtest: signal candle closes, entry at next candle open.
- Stop: opposite edge of opening range.
- Target: 1R from actual modeled entry (1:1).
- Risk budget: 1% of current equity, including estimated round-trip fees and
  slippage in sizing.
- Leverage: 10x maximum exposure cap, not a target risk multiplier.
- Maximum: one trade per New York session.
- Intrabar ambiguity: if SL and TP are both touched in one 5-minute candle,
  the backtest assumes the stop is hit first (conservative).

## Important modeling limits

1. OHLCV does not reveal the intrabar path. Stop-first handling is conservative,
   but cannot reproduce tick-level fills.
2. Funding payments are not included yet. Add historical funding data before
   interpreting long-period perpetual-futures results.
3. The fee and slippage assumptions in `config.yaml` are placeholders. Replace
   them with the account's actual fee tier and measured execution slippage.
4. Hyperliquid market symbol, contract precision, minimum size and collateral
   currency must be checked against live market metadata before order routing.
5. Live private-key order execution is intentionally disabled in this version.
   Do not change that guard until stop/TP trigger semantics, reduce-only behavior,
   position mode, precision and emergency-close behavior have been verified.
6. The strategy's opposite-range-edge stop is an explicit implementation
   assumption. The video summary does not define a unique mathematical stop
   placement rule.

## Setup

Python 3.11+ recommended.

```bash
python -m venv .venv
source .venv/bin/activate          # Linux/macOS
# .venv\\Scripts\\activate         # Windows PowerShell

pip install -r requirements.txt
cp .env.example .env
```

No API key is needed for public historical OHLCV downloads.

## Download candles

```bash
python main.py download --since 2025-01-01T00:00:00Z --until 2025-06-01T00:00:00Z
```

Check that the downloaded CSV contains continuous 5-minute candles, the three
New York range timestamps per session, and no unexpected gaps.

## Run backtest

```bash
python main.py backtest
```

Outputs:
- `results/trades.csv`
- `results/metrics.json`

## Tests

```bash
pytest -q
```

## No-lookahead design

- ORH/ORL are calculated only from the three completed range candles.
- Signals use the close of the current candle and the prior close.
- The backtest does not fill at the signal close: it enters at the next candle
  open, with adverse slippage.
- The backtest iterates chronologically and updates equity only after a trade
  exits.
- No centered rolling windows, negative shifts, future extrema, or future
  indicator values are used.

## Next engineering steps

1. Validate the exact Hyperliquid BTC perpetual market metadata and OHLCV
   availability for the chosen CCXT version.
2. Add historical funding-rate ingestion and funding cashflows.
3. Add walk-forward evaluation and a parameter-free holdout period.
4. Build a paper execution loop with persistent session/trade state.
5. Only after paper validation, implement and test exchange-side entry, SL and
   TP orders with small size and explicit emergency handling.
