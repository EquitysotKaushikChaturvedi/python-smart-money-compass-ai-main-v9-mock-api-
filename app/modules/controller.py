"""
File: modules/controller.py
Purpose: The "Librarian" (Data Organizer)

What this file does:
1. It organizes the candles neatly in the database.
2. It keeps "5-minute" candles separate from "1-hour" candles.
3. It ensures the Brain always receives the correct history list.

Why it exists:
- To prevent data mix-ups.
- To provide a simple way to "Add Candle" or "Get History".
"""

from app.modules.scaling import redis_client
from app.schemas import Candle
from typing import List
import json

class MultiTimeframeController:
    """
    Manages candle history per timeframe in Redis.
    Structure: candles:{symbol}:{timeframe} -> List of JSON candles
    """
    def __init__(self):
        pass

    def _get_key(self, symbol: str, timeframe: str) -> str:
        return f"candles:{symbol}:{timeframe}"

    async def add_candle(self, symbol: str, timeframe: str, candle: dict):
        """
        Adds a new candle to the history. 
        Enforces isolation between timeframes (different keys).
        """
        key = self._get_key(symbol, timeframe)
        # Ensure we keep enough history for the AI engine (e.g. 200+)
        await redis_client.push_candle(key, candle, limit=300)

    async def get_history(self, symbol: str, timeframe: str) -> List[Candle]:
        """
        Retrieves full candle history for a given symbol and timeframe.
        """
        key = self._get_key(symbol, timeframe)
        raw_candles = await redis_client.get_candles(key)
        
        # Convert back to Candle objects (pydantic)
        # Assuming raw_candles is a list of dicts
        try:
             # Redis wrapper returns dicts (json.loads)
            return [Candle(**c) for c in raw_candles]
        except Exception as e:
            print(f"Error parsing history for {key}: {e}")
            return []

    async def set_history(self, symbol: str, timeframe: str, candles: list):
        """
        Overwrites history for a specific timeframe.
        """
        key = self._get_key(symbol, timeframe)
        # Convert Pydantic objects to dicts if needed, but assuming dicts from API
        # If candles are dicts:
        await redis_client.set_history(key, candles)

mtf_controller = MultiTimeframeController()
