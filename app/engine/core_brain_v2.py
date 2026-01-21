"""
File: engine/core_brain_v2.py
Purpose: The "Visual Brain" (V2 Logic Core)
Responsibilities:
1. Orchestrate Multi-Timeframe Analysis.
2. Filter Patterns based on Hierarchy (1M > ... > 1m).
3. Generate Visual Trade Plans (Entry/SL/TP).
4. Output STRICT AI JSON v2.
Design Guarantee: NO Text Reasoning, NO Action Hints.
"""

from typing import List, Dict, Optional, Tuple
from datetime import datetime, timezone

# V2 Schemas
from app.schemas_v2 import (
    AIResponseV2, MarketContext, Candle, Pattern, GlobalPattern,
    Geometry, TradePlan, EntryMarker, StopLoss, Target,
    MetaPattern, PatternDirection, PatternStatus, ShapeType,
    VisualLayers, Summary, MetaInfo, Point, MarkerType
)

# V1 Imports (Reuse only, NO V1 Logic propagation)
from app.modules.controller import mtf_controller
from app.patterns.pattern_engine import PatternEngine
from app.schemas import UniversalPattern, SignalType # Imported only to read PatternEngine output

class CoreBrainV2:
    def __init__(self):
        self.pattern_engine = PatternEngine()
        self.priority_map = {
            "1M": 100, "1W": 90, "1D": 80, 
            "12h": 70, "8h": 60, "6h": 50, "4h": 40, "2h": 35,
            "1h": 30, "30m": 20, "15m": 10, "5m": 5, "3m": 2, "1m": 1
        }
    
    def _get_higher_timeframes(self, current_tf: str) -> List[str]:
        """Returns relevant higher timeframes for context."""
        order = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1D", "1W", "1M"]
        try:
            idx = order.index(current_tf)
            # Return next 3 higher timeframes if available
            return order[idx+1:idx+4]
        except ValueError:
            return []

    async def analyze(self, symbol: str, timeframe: str) -> AIResponseV2:
        """
        Main V2 Entry Point.
        Synchronous execution of multi-timeframe analysis.
        """
        # 1. Fetch Data (Current + Higher TFs)
        current_candles_v1 = await mtf_controller.get_history(symbol, timeframe)
        higher_tfs = self._get_higher_timeframes(timeframe)
        context_data = {}
        for h_tf in higher_tfs:
            context_data[h_tf] = await mtf_controller.get_history(symbol, h_tf)
            
        # 2. Logic: Core Analysis
        # Determine strict visual plan
        response = self._run_logic(symbol, timeframe, current_candles_v1, context_data)
        
        return response

    def _run_logic(self, symbol: str, timeframe: str, current_candles: List, context_data: Dict[str, List]) -> AIResponseV2:
        
        # Convert V1 Candles to V2 Candles for Output
        out_candles = [
            Candle(
                time=int(c.timestamp.timestamp()),
                open=c.open, high=c.high, low=c.low, close=c.close, volume=c.volume
            ) for c in current_candles[-100:] # Return last 100 for chart context
        ]
        
        # --- PATTERN DETECTION ---
        # 1. Detect on Current Timeframe
        # PatternEngine returns V1 UniversalPattern -> need conversion
        # We pass dummy signal info because PatternEngine expects it, but we ignore it.
        # This is the "Reuse Geometry" part.
        v1_response = self.pattern_engine.analyze_pattern(
            current_candles, symbol, timeframe, 
            final_signal=SignalType.HOLD, final_confidence=0.0, ai_reasoning=""
        )
        
        local_patterns_v1 = v1_response.patterns
        
        # 2. Detect on Higher Timeframes (Context)
        global_patterns_v2 = []
        dominant_direction = PatternDirection.NEUTRAL
        
        for h_tf, h_candles in context_data.items():
            if len(h_candles) < 50: continue
            
            h_resp = self.pattern_engine.analyze_pattern(
                h_candles, symbol, h_tf,
                final_signal=SignalType.HOLD, final_confidence=0.0, ai_reasoning=""
            )
            
            # If validated patterns exist on higher TF, promote the best one
            if h_resp.patterns:
                best_h = h_resp.patterns[0]
                # Convert to GlobalPattern
                gp = GlobalPattern(
                    global_pattern_id=best_h.id,
                    name=best_h.meta.name,
                    direction=PatternDirection(best_h.meta.direction.value),
                    origin_timeframe=h_tf,
                    confidence=best_h.meta.confidence,
                    targets=[] # We could calculate targets here if PatternEngine provided them in geometry
                )
                global_patterns_v2.append(gp)
                
                # Establish Dominance (First found is closest higher TF usually)
                if dominant_direction == PatternDirection.NEUTRAL:
                    dominant_direction = PatternDirection(best_h.meta.direction.value)

        # 3. Filter Local Patterns against Dominance
        # Only keep patterns that align with dominant direction OR if dominance is Neutral
        filtered_local_patterns = []
        for p in local_patterns_v1:
            p_dir = PatternDirection(p.meta.direction.value)
            
            # STRICT HIERARCHY RULE:
            # If Global is Bullish, Local Bearish is INVALIDATED/Hidden or Deprioritized.
            # Client said: "Lower TF signals cannot fight higher TF structure"
            
            if dominant_direction != PatternDirection.NEUTRAL and p_dir != dominant_direction:
                # Conflict found. Skip this pattern for trading, but maybe show as "Invalidated"?
                # For cleaner charts, we just omit it or mark pattern status INVALIDATED.
                continue 
            
            filtered_local_patterns.append(p)

        # 4. Construct V2 Patterns & Trade Plan
        final_patterns_v2 = []
        bullish_names = []
        bearish_names = []
        
        for p in filtered_local_patterns:
            # Convert Geometry (V1 -> V2)
            # V1 Point: time, price
            # V2 Point: time, price (Compatible)
            
            # Helper to convert list of objects
            def conv_pts(pts): return [Point(time=int(pt.time), price=pt.price) for pt in pts]
            
            v2_geo = Geometry(
                lines=[], shapes=[], zones=[], points=conv_pts(p.geometry.points)
            )
            
            # Map Lines
            for l in p.geometry.lines:
                # Map logic for line types
                v2_geo.lines.append(l) # Pydantic alias handling should make this compatible if dict/keys match
                # Wait, schemas might differ slightly. Let's do explicit conversion to be safe.
                # V1: from_pt, to_pt. V2: same.
                pass 
            
            # Because V1 PatternEngine puts lines in `p.geometry.lines` (List[LineObj]),
            # and `LineObj` in V1 and V2 are very similar, we can reuse dict dump.
            v2_geo = Geometry(**p.geometry.dict())

            # Trade Plan Calculation (Visual Only)
            trade_plan = None
            
            # Confluence Check:
            # 1. Pattern Status CONFIRMED?
            # 2. Risk/Reward (implied by PatternEngine levels?)
            
            # We recalculate levels here explicitly or use PatternEngine's levels if trusted.
            # PatternEngine `_calculate_levels` is private but called in `analyze_pattern` to populate `main_signal`.
            # But `main_signal` is tied to the BEST pattern.
            # We need levels for EACH pattern if we want to show multiple.
            # For V2, we only support ONE pending trade setup usually.
            
            # Let's perform a simple check. If this is the TOP priority pattern and aligns with dominance:
            is_tradeable = (p.meta.status == "CONFIRMED" and p.meta.confidence > 0.65)
            
            if is_tradeable:
                # We need to calculate levels since V1 PatternEngine only populates SignalObj for the single best one.
                # We can call the internal method if we change access, or replicate logic.
                # Simpler: Replicate basic ATR logic here or make `_calculate_levels` public in PatternEngine.
                # Prefer not to modify PatternEngine too much.
                # We will import `calculate_atr` and do it here. 
                levels = self._calculate_visual_levels(p, current_candles)
                
                if levels:
                    trade_plan = TradePlan(
                        entry=EntryMarker(
                            time=int(current_candles[-1].timestamp.timestamp()),
                            price=levels['entry'],
                            type=MarkerType.ARROW_UP if p.meta.direction.value == "BULLISH" else MarkerType.ARROW_DOWN,
                            color="#00FF00" if p.meta.direction.value == "BULLISH" else "#FF0000"
                        ),
                        stop_loss=StopLoss(price=levels['stop_loss']),
                        targets=[Target(price=t) for t in levels['targets']]
                    )
            
            # Create V2 Pattern
            pat_v2 = Pattern(
                pattern_id=p.id,
                meta=MetaPattern(
                    name=p.meta.name,
                    direction=PatternDirection(p.meta.direction.value),
                    status=PatternStatus(p.meta.status.value),
                    confidence=p.meta.confidence,
                    timestamp=int(datetime.now(timezone.utc).timestamp())
                ),
                geometry=v2_geo,
                trade_plan=trade_plan,
                priority=1
            )
            final_patterns_v2.append(pat_v2)
            
            if p.meta.direction.value == "BULLISH": bullish_names.append(p.meta.name)
            elif p.meta.direction.value == "BEARISH": bearish_names.append(p.meta.name)

        # 5. Build Response
        timestamp_iso = datetime.now(timezone.utc).isoformat()
        
        return AIResponseV2(
            market=MarketContext(
                symbol=symbol,
                timeframe=timeframe,
                exchange="Binance",
                timestamp=timestamp_iso,
            ),
            candles=[], # EMPTY to save bandwidth (Frontend Request)
            global_patterns=global_patterns_v2,
            patterns=final_patterns_v2[:3], # Top 3 only
            summary=Summary(
                bullish_patterns=bullish_names,
                bearish_patterns=bearish_names,
                neutral_patterns=[] 
            )
        )

    def _calculate_visual_levels(self, pattern, candles: List) -> Optional[Dict]:
        """
        Replicates visual level logic purely for V2 output.
        """
        if not candles: return None
        # Simple ATR-based logic for visual consistency
        import pandas as pd
        from app.engine.indicators import calculate_atr
        
        # We need a DataFrame for indicators
        df = pd.DataFrame([c.dict() for c in candles])
        atr_series = calculate_atr(df['high'], df['low'], df['close'], 14)
        atr = atr_series.iloc[-1]
        close = candles[-1].close
        
        sl = 0.0
        tp1 = 0.0
        tp2 = 0.0
        
        if pattern.meta.direction.value == "BULLISH":
            sl = close - (2 * atr)
            tp1 = close + (1.5 * (close - sl))
            tp2 = close + (3.0 * (close - sl))
        elif pattern.meta.direction.value == "BEARISH":
            sl = close + (2 * atr)
            tp1 = close - (1.5 * (sl - close))
            tp2 = close - (3.0 * (sl - close))
            
        return {"entry": close, "stop_loss": sl, "targets": [tp1, tp2]}
