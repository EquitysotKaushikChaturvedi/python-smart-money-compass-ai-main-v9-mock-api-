"""
File: modules/quality.py
Role: Safety Utilities & Cooldown Manager
-----------------------------------------
Responsibilities:
1. Manages Trade Cooldowns (Redis State).
2. Defines Timeframe Hierarchy (HTF Mapping).
3. Provides helper logic for noise/direction checks.
* Note: Active scoring logic is now in app/engine/signal_engine.py
"""

from app.schemas import AnalysisResponse, SignalType
from app.config import CONFIDENCE_THRESHOLDS, COOLDOWN_SECONDS
from app.modules.scaling import redis_client
from datetime import datetime, timedelta
import json
import logging

# Setup logger
logger = logging.getLogger("quality_gate")

class SignalQualityGate:
    """
    Module 1: Signal Quality Gate
    Reduces noise and allows BUY/SELL only when edge exists.
    """
    def __init__(self):
        # Mapping: Lower TF -> Higher TF for Trend Confirmation
        self.htf_mapping = {
            "1m": "3m",  # 1m checks 3m
            "3m": "5m",
            "5m": "15m", # 5m checks 15m
            "15m": "30m",
            "30m": "1h",
            "1h": "2h",
            "2h": "4h",
            "4h": "6h",
            "6h": "8h",
            "8h": "12h",
            "12h": "1d",
            "1d": "1w",
            "1w": "1M",
            "1M": None
        }

    async def _check_cooldown(self, symbol: str, timeframe: str) -> bool:
        """
        Returns True if we are in cooldown (should HOLD).
        Safety: If Redis fails, we must Assume Cooldown (HOLD) to prevent spam/safety breach.
        """
        key = f"last_signal_time:{symbol}:{timeframe}"
        try:
            last_ts = await redis_client.get(key)
            if last_ts:
                try:
                    last_time = datetime.fromisoformat(last_ts)
                    cooldown_period = COOLDOWN_SECONDS.get(timeframe, 60)
                    if datetime.utcnow() - last_time < timedelta(seconds=cooldown_period):
                        return True
                except ValueError:
                    pass 
        except Exception as e:
            logger.error(f"Redis Cooldown Check Failed: {e}. Defaulting to TRUE (Safe Mode).")
            return True # FAIL-SAFE: Assume cooldown is active if DB is down.

        return False

    async def _update_cooldown(self, symbol: str, timeframe: str):
        """
        Updates the last signal time to NOW.
        """
        key = f"last_signal_time:{symbol}:{timeframe}"
        try:
            await redis_client.set(key, datetime.utcnow().isoformat())
        except Exception as e:
            logger.error(f"Redis Cooldown Update Failed: {e}.")

    async def _get_htf_signal(self, symbol: str, timeframe: str) -> str:
        """
        Fetches the latest signal of the Higher Timeframe from Redis.
        """
        htf = self.htf_mapping.get(timeframe)
        if not htf:
            return None 
        
        key = f"signal:latest:{symbol}:{htf}"
        data = await redis_client.get(key)
        if data:
            try:
                response = json.loads(data)
                return response.get("signal")
            except:
                return None
        return None

    def _is_noise_or_volatility(self, candle: dict) -> bool:
        """
        Checks for:
        1. Noise (Movement < 0.05%)
        2. Abnormal Volatility (Simplistic check for now, can be expanded)
        """
        if not candle:
            return False 
        
        try:
            open_p = float(candle.get('open', 0))
            if open_p == 0: return False
            
            high_p = float(candle.get('high', open_p))
            low_p = float(candle.get('low', open_p))
            close_p = float(candle.get('close', open_p))
            
            # Range percentage
            range_pct = (high_p - low_p) / open_p
            
            # Noise Check: < 0.05%
            if range_pct < 0.0005:
                return True
                
            return False
        except:
            return False

    def _check_directional_confirmation(self, signal: SignalType, candle: dict) -> bool:
        """
        Strict Rule: 
        BUY -> Candle must be GREEN (Close > Open)
        SELL -> Candle must be RED (Close < Open)
        """
        if not candle: return True
        try:
            open_p = float(candle.get('open', 0))
            close_p = float(candle.get('close', 0))
            
            if signal == SignalType.BUY:
                return close_p > open_p
            elif signal == SignalType.SELL:
                return close_p < open_p
        except:
            pass
        return True

    async def apply_filters(self, response: AnalysisResponse, current_candle: dict = None) -> AnalysisResponse:
        """
        Applies ALL Strict Institutional Filters.
        Order: Confidence -> Direction -> Volatility -> MTF -> Cooldown
        """
        
        # 0. Default: Prepare for HOLD unless proven otherwise
        original_signal = response.signal
        if original_signal == SignalType.HOLD:
            return response 

        # --- 1. Confidence Gate (STRICT) ---
        # Requirement: >= 0.80 for 1m/5m/1h/4h/1d (from Config)
        threshold = CONFIDENCE_THRESHOLDS.get(response.timeframe, 0.80) 
        if response.confidence < threshold:
            response.signal = SignalType.HOLD
            response.reasoning += f" [Filtered: Low Confidence {response.confidence:.2f} < {threshold}]"
            response.action_hint = "Wait for high-confidence setup."
            return response

        # --- 2. Directional Confirmation ---
        if not self._check_directional_confirmation(original_signal, current_candle):
            response.signal = SignalType.HOLD
            response.reasoning += " [Filtered: Candle Color Mismatch]"
            response.action_hint = "Price action contradicts signal direction."
            return response

        # --- 3. Sideways / Regime Filter ---
        adx = response.indicators.get("adx")
        rsi = response.indicators.get("rsi")
        
        # ADX Check Removed (ADX not calculated in this version)
        # If ADX logic is needed later, add 'adx' to Indicators module first.
             
        # RSI Choppy (45-55)
        if rsi and isinstance(rsi, (int, float)) and 45 <= rsi <= 55:
            response.signal = SignalType.HOLD
            response.reasoning += f" [Filtered: RSI Neutral {rsi:.1f}]"
            response.action_hint = "No momentum."
            return response

        # --- 4. Trend Confirmation (MTF) ---
        htf_signal = await self._get_htf_signal(response.symbol, response.timeframe)
        if htf_signal:
            # STRICT: Lower TF cannot oppose Higher TF
            # BUY vs SELL -> BLOCK
            # SELL vs BUY -> BLOCK
            if original_signal == SignalType.BUY and htf_signal == "SELL":
                 response.signal = SignalType.HOLD
                 response.reasoning += f" [Filtered: MTF Conflict (HTF SELL)]"
                 response.action_hint = f"Counter-trend trade blocked."
                 return response
            
            if original_signal == SignalType.SELL and htf_signal == "BUY":
                 response.signal = SignalType.HOLD
                 response.reasoning += f" [Filtered: MTF Conflict (HTF BUY)]"
                 response.action_hint = f"Counter-trend trade blocked."
                 return response

        # --- 5. Volatility / Noise ---
        if self._is_noise_or_volatility(current_candle):
            response.signal = SignalType.HOLD
            response.reasoning += " [Filtered: Noise/Low Volatility]"
            response.action_hint = "Candle movement too small."
            return response

        # --- 6. Cooldown Filter ---
        in_cooldown = await self._check_cooldown(response.symbol, response.timeframe)
        if in_cooldown:
            response.signal = SignalType.HOLD
            response.reasoning += " [Filtered: Cooldown Active]"
            response.action_hint = "Signal ignored due to recent activity."
            return response
            
        # --- 7. Fake Breakout / Reversal (Simple Logic) ---
        # Hard to do without previous candle history here. 
        # Relying on 'Directional Confirmation' (Layer 2) handles immediate reversal cases reasonably well for now.

        return response

    async def process(self, response: AnalysisResponse, current_candle: dict = None) -> AnalysisResponse:
        """
        Main entry point.
        """
        filtered_response = await self.apply_filters(response, current_candle)
        
        if filtered_response.signal != SignalType.HOLD:
            await self._update_cooldown(response.symbol, response.timeframe)
            
        return filtered_response

quality_gate = SignalQualityGate()
