"""
File: config.py
Purpose: The "Settings Menu" (Configuration)

What this file does:
1. It holds all the magic numbers (Thresholds, Timeouts).
2. It sets the rules: "Confidence must be 80% to Buy".
3. It reads your secrets (API Keys) securely.

Why it exists:
- To keep the code clean. We don't hide numbers in the logic.
- We change settings HERE, not in the code.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# Redis Configuration
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# Binance Configuration
BINANCE_SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
DEFAULT_TIMEFRAME = "5m"

# Trading Configuration
# Options: "long_only", "long_short"
TRADING_MODE = os.getenv("TRADING_MODE", "long_only") 

# Quality Gate Thresholds (Confidence)
# Quality Gate Thresholds (Confidence)
CONFIDENCE_THRESHOLDS = {
    "1m": 0.80, # STRICT INSTITUTIONAL UPGRADE
    "3m": 0.80,
    "5m": 0.80,
    "15m": 0.80,
    "30m": 0.80,
    "1h": 0.80,
    "2h": 0.80,
    "4h": 0.80,
    "6h": 0.80,
    "8h": 0.80,
    "12h": 0.80,
    "1d": 0.80,
    "1w": 0.80,
    "1M": 0.80
}

# Backfill Configuration
BACKFILL_LOOKBACK = 1000 # Number of candles to fetch on startup

# Cooldown Settings (in seconds)
COOLDOWN_SECONDS = {
    "1m": 60,
    "3m": 120,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "2h": 7200,
    "4h": 14400,
    "6h": 21600,
    "8h": 28800,
    "12h": 43200,
    "1d": 86400,
    "1w": 604800,
    "1M": 2592000
}
