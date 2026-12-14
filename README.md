# uorbtrade — BTC/USDC Hyperliquid ORB Trading Bot

<p align="center">
  <img src="public/logo_uorbtrade.png" alt="uorbtrade logo" width="260"/>
</p>

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-passing-green.svg)]()

Professional-grade Python trading bot implementing the **Opening Range Breakout (ORB)** strategy for **BTC/USDC perpetual on Hyperliquid**. Built with clean architecture, comprehensive backtesting, SQLite persistence, and Telegram control.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           uorbtrade SYSTEM ARCHITECTURE                       │
└─────────────────────────────────────────────────────────────────────────────┘

┌──────────────┐     ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   CLI / API  │────▶│  CONFIG      │────▶│  DATA        │────▶│  STRATEGY    │
│  (Commands)  │     │  (YAML+ENV)  │     │  (OHLCV)     │     │  (Signals)   │
└──────────────┘     └──────────────┘     └──────────────┘     └──────────────┘
                           │                    │                    │
                           ▼                    ▼                    ▼
                    ┌──────────────┐     ┌──────────────┐     ┌──────────────┐
                    │  EXCHANGE    │     │  BACKTEST    │     │  RISK        │
                    │  (Hyperliquid)│     │  (Event-driven)│   │  (Sizing)    │
                    └──────────────┘     └──────────────┘     └──────────────┘
                           │                    │                    │
                           ▼                    ▼                    ▼
                    ┌────────────────────────────────────────────────────────┐
                    │                    STORAGE (SQLite)                     │
                    │  ┌─────────┐  ┌─────────────┐  ┌────────────────────┐  │
                    │  │ Trades  │  │ Backtest    │  │ Reports (D/W/M)    │  │
                    │  │ Table   │  │ Runs Table  │  │ (PnL Aggregation)  │  │
                    │  └─────────┘  └─────────────┘  └────────────────────┘  │
                    └────────────────────────────────────────────────────────┘
                           │
                           ▼
                    ┌──────────────┐     ┌──────────────┐
                    │  TELEGRAM    │     │  PAPER /     │
                    │  BOT (PTB)   │     │  LIVE*       │
                    └──────────────┘     └──────────────┘
                           │
                    Commands: /start /status /pause /stop /stopentry
                              /forceexit /balance /reload_config
                              /whitelist /blacklist
                          
                    * Live trading intentionally disabled
```

---

## Strategy: Opening Range Breakout (ORB)

| Parameter | Value |
|-----------|-------|
| **Market** | BTC/USDC:USDC perpetual on Hyperliquid |
| **Timeframe** | 5 minutes |
| **Timezone** | America/New_York (DST-aware) |
| **Range Candles** | 3 (09:15, 09:20, 09:25 ET) |
| **Session Start** | 09:30 ET |
| **ORH/ORL** | Highest high / Lowest low of range candles |
| **Signal** | First bullish close > ORH or bearish close < ORL after 09:30 |
| **Entry** | Next candle open (with slippage) |
| **Stop** | Opposite range edge |
| **Target** | 1R (1:1 risk/reward) |
| **Risk** | 1% equity per trade (includes fees + slippage) |
| **Max Leverage** | 10x |
| **Max Trades/Session** | 1 |

---

## Quick Start

### Prerequisites
- Python 3.11+
- Git

### Installation

```bash
# Clone repository
git clone https://github.com/usipipo/uorbtrade.git
cd uorbtrade

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows PowerShell

# Install dependencies
pip install -r requirements.txt

# Create configuration
uorbtrade create-config

# Configure credentials (copy .env.example to .env and fill in)
cp .env.example .env
# Edit .env with your Telegram bot token and Hyperliquid wallet
```

### Configuration via Environment Variables

The bot uses `UORBTRADE__` prefix for all environment variables:

```bash
# .env file
UORBTRADE__TELEGRAM__TOKEN=123456789:AAYourBotTokenHere
UORBTRADE__TELEGRAM__CHAT_ID=123456789
UORBTRADE__TELEGRAM__CHANNEL_ID=-1001234567890

UORBTRADE__EXCHANGE__PRIVATE_KEY=0xYourPrivateKeyHere
UORBTRADE__EXCHANGE__WALLET_ADDRESS=0xYourWalletAddressHere
```

Or configure via `user_data/config/config.yaml` directly.

---

## CLI Commands

The bot uses a **Freqtrade-style CLI** with subcommands:

```bash
# Show all commands
uorbtrade --help

# Configuration
uorbtrade create-config                    # Create config from template
uorbtrade show-config                      # Show merged config (secrets masked)
uorbtrade show-config --show-sensitive     # Show config with secrets

# User directory
uorbtrade create-userdir --userdir user_data  # Create user_data structure

# Data management
uorbtrade download-data --timerange 20250101-20251231  # Download OHLCV
uorbtrade download-data --exchange hyperliquid --timeframes 5m 1h --pairs "BTC/USDC:USDC"
uorbtrade list-data                              # List available data files

# Strategy management
uorbtrade new-strategy --strategy my_strat --template full
uorbtrade list-strategies

# Backtesting
uorbtrade backtest                              # Run backtest
uorbtrade backtest --export                     # Export results to JSON
uorbtrade backtest --csv path/to/data.csv       # Use specific CSV
```

### Legacy Commands (still supported)

```bash
python main.py download --since 2025-01-01T00:00:00Z --until 2025-12-31T23:59:59Z
python main.py backtest
```

---

## Telegram Bot Control

Start the Telegram bot for remote control:

```bash
# Requires TELEGRAM_TOKEN and CHAT_ID in .env or config.yaml
uorbtrade run-telegram-bot
# Or directly:
python -m orb_bot.bot.telegram_bot
```

### Available Commands

| Command | Description |
|---------|-------------|
| `/start` | Welcome message and bot info |
| `/status` | Current bot status (paused, mode, equity) |
| `/pause` | Pause new trade entries |
| `/stop` | Stop bot completely (flattens positions) |
| `/stopentry` | Stop new entries but manage existing |
| `/forceexit [trade_id]` | Force close trade (or all) |
| `/fx [trade_id]` | Alias for forceexit |
| `/balance` | Show current equity |
| `/balancefull` | Detailed balance info |
| `/reload_config` | Reload configuration |
| `/whitelist` | Show whitelist (informational) |
| `/blacklist` | Show blacklist (informational) |

### Trade Notifications

Configure `channel_id` in config to receive trade tickets:

```
🟢 *ORB ENTRY*
*Symbol:* `BTC/USDC:USDC`
*Side:* LONG
*Direction:* 🟢
*Entry Price:* `60432.50`
*Time:* `2025-01-15 14:30:00`
*Stop:* `60120.00`
*Target:* `60745.00`
```

---

## Project Structure

```
uorbtrade/
├── main.py                    # Entry point (legacy)
├── pyproject.toml             # Project config
├── requirements.txt           # Dependencies
├── .env.example               # Environment template
├── LICENSE                    # GPL v3
├── CONTRIBUTING.md            # Contribution guide
├── CODE_OF_CONDUCT.md         # Code of conduct
├── adr/                       # Architecture Decision Records
├── orb_bot/                   # Main package
│   ├── __init__.py            # Public exports
│   ├── __main__.py            # CLI entry point
│   ├── constants.py           # Constants
│   ├── exceptions.py          # Custom exceptions
│   ├── system.py              # System utilities
│   ├── logging_config.py      # Logging setup
│   ├── config.py              # Config loader (YAML + ENV)
│   ├── data.py                # OHLCV handling + CCXT download
│   ├── risk.py                # Position sizing + risk
│   ├── tracking.py            # Session state persistence
│   ├── store.py               # SQLite storage (trades, runs, reports)
│   ├── report.py              # Daily/Weekly/Monthly PnL reports
│   ├── strategy/              # Strategy package
│   │   ├── __init__.py        # build_orb_signals() (packaged)
│   │   └── ...
│   ├── bot/                   # Bot execution package
│   │   ├── __init__.py
│   │   ├── backtest.py        # Event-driven backtest engine
│   │   ├── cli.py             # Legacy CLI
│   │   ├── paper.py           # Paper trading (placeholder)
│   │   ├── live.py            # Live trading (DISABLED)
│   │   └── telegram_bot.py    # Telegram bot (PTB v22)
│   └── commands/              # New Freqtrade-style CLI
│       ├── __init__.py
│       ├── arguments.py       # Argument parser
│       ├── cli_options.py     # CLI option definitions
│       ├── config_commands.py
│       ├── data_commands.py
│       ├── deploy_commands.py
│       ├── backtest_commands.py
│       └── strategy_commands.py
├── user_data/                 # User data (gitignored)
│   ├── config/
│   │   ├── config.yaml        # Main configuration
│   │   └── config_example.yaml
│   ├── data/                  # OHLCV CSV files
│   ├── backtest_results/      # Backtest outputs
│   ├── logs/                  # Log files
│   ├── strategies/            # Custom strategies
│   │   └── orb_v1/            # Example plugin strategy
│   └── .env.example           # User-specific env template
└── tests/                     # Unit tests
    ├── test_strategy.py
    ├── test_risk.py
    ├── test_backtest.py
    ├── test_report.py
    └── test_tracking.py
```

---

## Data Flow

```
1. DOWNLOAD DATA
   ┌─────────────┐
   │ Hyperliquid │──── fetch_ohlcv() ────▶ CSV (user_data/data/)
   │  (CCXT)     │     5m candles
   └─────────────┘

2. BACKTEST
   ┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
   │  Load CSV   │────▶│ build_orb   │────▶│ Event-driven│────▶│  SQLite +   │
   │  normalize  │     │ _signals()  │     │  backtest   │     │  CSV Output │
   └─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                            │                    │
                            ▼                    ▼
                     ┌─────────────┐     ┌─────────────┐
                     │  Strategy   │     │   Risk      │
                     │  (ORB v1)   │     │  (1% equity)│
                     └─────────────┘     └─────────────┘

3. REPORTS
   ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
   │   Trades    │────▶│ _period_    │────▶│  SQLite     │
   │   DataFrame │     │ report()    │     │  trade_     │
   └─────────────┘     │  (D/W/M)    │     │  reports    │
                       └─────────────┘     └─────────────┘
```

---

## Configuration

### Main Config: `user_data/config/config.yaml`

```yaml
exchange:
  id: hyperliquid
  symbol: "BTC/USDC:USDC"
  timeframe: "5m"
  default_type: "swap"
  testnet: false

strategy:
  name: "orb"              # "orb" (packaged) or "orb_v1" (plugin)
  params:
    timezone: "America/New_York"
    range_start: "09:15"
    range_candles: 3
    session_start: "09:30"
    require_bullish_bearish_body: true
    reward_risk: 1.0
    stop_mode: "opposite_range_edge"
    max_trades_per_session: 1

risk:
  risk_per_trade: 0.01
  leverage: 10.0
  max_leverage: 10.0
  taker_fee_rate: 0.0005
  slippage_bps: 2.0

telegram:
  enabled: true
  token: ""                # Or use UORBTRADE__TELEGRAM__TOKEN
  chat_id: ""              # Or use UORBTRADE__TELEGRAM__CHAT_ID
  channel_id: ""           # For trade notifications

runtime:
  mode: "paper"            # paper | demo (live disabled)
```

---

## Strategy Plugins

Create custom strategies in `user_data/strategies/`:

```bash
uorbtrade new-strategy --strategy my_strat --template full
```

Implement `build_signals(candles, config)` returning DataFrame with signal columns.

Activate in config:
```yaml
strategy:
  name: "my_strat"
  params:
    # your custom params
```

---

## Testing

```bash
# Run all tests
pytest -q

# Run specific test file
pytest tests/test_strategy.py -v

# Run with coverage
pytest --cov=orb_bot --cov-report=term-missing
```

---

## Important Notes

### ⚠️ Live Trading Disabled

Live order execution is **intentionally disabled** (`orb_bot/bot/live.py` raises `RuntimeError`). 

Before enabling:
- Verify Hyperliquid stop/TP trigger semantics
- Confirm reduce-only behavior
- Validate position mode (hedge vs one-way)
- Check precision and min quantity
- Test emergency close procedures

### 📊 Modeling Limitations

1. **OHLCV-only backtest** — no intrabar path, stop-first is conservative
2. **No funding rates** — not included in PnL (perpetual futures)
3. **Fee/slippage are estimates** — replace with your actual tier measurements
4. **No tick-level simulation** — 5m candles only

### 🔒 Security

- Never commit `.env` or real credentials
- `.gitignore` excludes `user_data/data/`, `user_data/backtest_results/`, `*.db`
- Telegram token and Hyperliquid keys via environment variables only
- Private key format: 64 hex chars with optional `0x` prefix

---

## License

GNU General Public License v3.0 — see [LICENSE](LICENSE)

Inspired by [Freqtrade](https://github.com/freqtrade/freqtrade) architecture and patterns.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on:
- Code style (ruff, mypy)
- Commit format (Conventional Commits)
- Testing requirements
- PR process

---

## Support

- Issues: [GitHub Issues](https://github.com/usipipo/uorbtrade/issues)
- Documentation: [GitHub Wiki](https://github.com/usipipo/uorbtrade/wiki)