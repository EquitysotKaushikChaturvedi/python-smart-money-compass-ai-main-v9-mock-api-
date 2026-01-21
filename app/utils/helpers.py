"""
File: helpers.py
Purpose:
- General utility functions for the application.
- Centralized logging configuration.

Responsibilities:
- Setup structured logging.
"""
import logging
import sys

def setup_logger(name: str = "ai_signal_engine") -> logging.Logger:
    """
    Configures and returns a structured logger.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger

logger = setup_logger()

# --- Safety Fallbacks ---
from datetime import datetime
from app.schemas import (
    UniversalResponse, MarketMetadata, SignalObj, SignalType
)

def create_safe_fallback_response(symbol: str, timeframe: str, reason: str = "System Safeguard Active") -> UniversalResponse:
    """
    Generates a valid, strict JSON response defaulting to HOLD.
    Used when Redis is down or data is corrupted.
    """
    now_iso = datetime.utcnow().isoformat()
    
    return UniversalResponse(
        market=MarketMetadata(
            symbol=symbol,
            timeframe=timeframe,
            timestamp=now_iso,
            exchange="Binance"
        ),
        signals=[
            SignalObj(
                type=SignalType.HOLD,
                confidence=0.0,
                action_hint="Wait. System is securing connection.",
                reasoning=f"Reason: {reason}. Signal defaulted to HOLD for safety."
            )
        ],
        patterns=[],
        candles=[],
        markers=[]
    )
