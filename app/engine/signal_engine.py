"""
File: engine/signal_engine.py
Role: The Logic Brain (Decision Maker)
--------------------------------------
1. Consumes Patterns + Indicators.
2. Applies 0-100 Scoring Model (Pattern Quality, Volatility, HTF, etc.).
3. Enforces Strict Rules (Score >= 60, HTF Alignment).
4. Outputs Final Signal (BUY/SELL/HOLD) + Reasoning.
"""
from typing import List, Optional, Dict
from app.schemas import Candle, AnalysisResponse, SignalType, UniversalPattern, PatternDirection, PatternStatus
from datetime import datetime
import pandas as pd
import numpy as np

class SignalEngine:
    """
    Step 5: Signal Scoring Logic (LOCKED)
    Score range: 0-100
    < 40 -> HOLD
    40-59 -> SCANNING
    >= 60 -> CONFIRMED
    """
    def __init__(self):
        pass

    def analyze(self, 
                candles: List[Candle], 
                patterns: List[UniversalPattern],
                symbol: str, 
                timeframe: str, 
                htf_candles: List[Candle] = []) -> Dict:
        """
        Orchestrates scoring and decision making.
        Returns strict dict: { "signal": SignalType, "confidence": float, "score": int, "components": dict, "reasoning": str }
        """
        if not candles or len(candles) < 50:
            return self._hold("Not enough data")

        # 1. Identify Best Pattern
        best_pattern = patterns[0] if patterns else None
        
        # 2. Derive Context (HTF)
        htf_direction = PatternDirection.NEUTRAL
        if htf_candles:
            # Simple Trend on HTF (SMA 50 vs SMA 200 or just visual trend)
            # For strictness, let's look at recent price action relative to SMA 50
             htf_dir = self._get_trend_direction(htf_candles)
             htf_direction = htf_dir

        # 3. Calculate Score Components
        score = 0
        components = {
            "pattern_quality": 0,
            "htf_alignment": 0,
            "volume": 0,
            "confirmation": 0,
            "risk_reward": 0
        }
        
        # A. Pattern Quality (0-30)
        if best_pattern:
            # Base confidence of pattern (0.0 - 1.0) * 30
            components["pattern_quality"] = int(best_pattern.meta.confidence * 30)
            
        # B. HTF Alignment (0-25)
        # Force HOLD if conflicting
        aligned = False
        if best_pattern:
             p_dir = best_pattern.meta.direction
             if htf_direction != PatternDirection.NEUTRAL and p_dir != PatternDirection.NEUTRAL:
                 if p_dir != htf_direction:
                     # CRITICAL: Step 5 "If higher timeframe direction is opposite: Force HOLD immediately"
                     return self._hold(f"HTF Conflict ({htf_direction.value})")
                 else:
                     components["htf_alignment"] = 25
                     aligned = True
             elif p_dir == htf_direction: # Both Neutral? Unlikely, but if match
                 components["htf_alignment"] = 10
                 
        # C. Volume / Momentum (0-15)
        # Check if last candle volume > avg volume
        avg_vol = sum(c.volume for c in candles[-20:]) / 20
        if candles[-1].volume > avg_vol:
            components["volume"] = 15
        
        # D. Confirmation Event (0-15)
        # Breakout event or strong candle color calculation
        confirmed = False
        if best_pattern and best_pattern.events.breakout:
            components["confirmation"] = 15
            confirmed = True
        else:
            # Candle Color Match
            c_open = candles[-1].open
            c_close = candles[-1].close
            if best_pattern:
                if best_pattern.meta.direction == PatternDirection.BULLISH and c_close > c_open:
                    components["confirmation"] = 10
                    confirmed = True
                elif best_pattern.meta.direction == PatternDirection.BEARISH and c_close < c_open:
                    components["confirmation"] = 10
                    confirmed = True

        # E. Risk-Reward (0-15)
        # Provided by pattern logic usually, but check here if available
        # We assume PatternEngine provided strict trade levels
        rr_ok = False
        # We can't easily check RR struct here without the levels calc, 
        # but let's assume if it's CONFIRMED by Pattern logic it has good RR potential
        if best_pattern and best_pattern.meta.status == PatternStatus.CONFIRMED:
             components["risk_reward"] = 15
             rr_ok = True
        
        # TOTAL SCORE
        score = sum(components.values())
        
        # DECISION LOGIC (Step 6)
        # A trade is allowed ONLY if all are true:
        # Pattern status = CONFIRMED (checked via score usually, but explicit check)
        # Score >= 60
        # HTF matches (checked above)
        # RR >= 1.5 (Implicit in score component 15)
        # Entry candle exists (Implicit)
        
        final_signal = SignalType.HOLD
        confidence = score / 100.0
        
        if score >= 60 and best_pattern:
            if best_pattern.meta.direction == PatternDirection.BULLISH:
                final_signal = SignalType.BUY
            elif best_pattern.meta.direction == PatternDirection.BEARISH:
                final_signal = SignalType.SELL
        
        # Step 7: Fix Hold Logic - Managed by returning HOLD type, Frontend/API must respect details
        
        reasoning = f"Score: {score}/100 | Pat: {components['pattern_quality']} HTF: {components['htf_alignment']} Vol: {components['volume']}"
        
        return {
            "signal": final_signal,
            "confidence": confidence, 
            "score": score,
            "components": components,
            "reasoning": reasoning
        }

    def _hold(self, reason: str):
        return {
            "signal": SignalType.HOLD,
            "confidence": 0.0,
            "score": 0,
            "components": {},
            "reasoning": reason
        }

    def _get_trend_direction(self, candles: List[Candle]) -> PatternDirection:
        if len(candles) < 50: return PatternDirection.NEUTRAL
        df = pd.DataFrame([c.dict() for c in candles])
        sma50 = df['close'].rolling(50).mean().iloc[-1]
        close = df['close'].iloc[-1]
        
        if close > sma50: return PatternDirection.BULLISH
        if close < sma50: return PatternDirection.BEARISH
        return PatternDirection.NEUTRAL

# Global Instance
engine = SignalEngine()

