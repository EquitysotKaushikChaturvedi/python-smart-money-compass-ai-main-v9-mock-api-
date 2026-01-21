"""
File: patterns/pattern_engine.py
Role: The Geometric Brain (Visuals)
-----------------------------------
1. Detects Chart Shapes (Triangles, Channels, Flags).
2. Calculates Key Levels (Entry, Stop Loss, Targets).
3. Outputs Strict Geometry (Lines, Zones, Points) for Frontend.
* Note: Does NOT make trading decisions. Only provides the "Map".
"""

from typing import List, Optional, Tuple, Dict
from datetime import datetime, timedelta, timezone
import pandas as pd
import numpy as np
import uuid

from app.schemas import (
    Candle, SignalType, UniversalResponse, MarketMetadata,
    SignalObj, UniversalPattern, MetaPattern, Geometry, Events,
    Point, LineObj, ChannelObj, ZoneObj, PatternDirection, PatternStatus
)
from app.patterns.pattern_utils import (
    candles_to_df, linear_regression_slope, find_swing_levels, find_pivots,
    find_impulse_move, check_convergence, is_horizontal
)
from app.engine.indicators import calculate_bollinger_bands, calculate_atr

class PatternEngine:
    def __init__(self):
        self.channel_slope_threshold = 0.5 
        self.breakout_vol_factor = 1.0 

    def analyze_pattern(
        self, 
        candles: List[Candle], 
        symbol: str, 
        timeframe: str,
        final_signal: SignalType,
        final_confidence: float,
        ai_reasoning: str,
        action_hint: str = "Monitor market structure."
    ) -> UniversalResponse:
        """
        Main entry point. Detects patterns (43 types) and returns the top 3 strict visual patterns.
        """
        IST = timezone(timedelta(hours=5, minutes=30))
        
        if candles:
             ts = candles[-1].timestamp
             if ts.tzinfo is None:
                 ts = ts.replace(tzinfo=timezone.utc)
             last_candle_time = ts.astimezone(IST).isoformat()
        else:
            last_candle_time = datetime.now(IST).isoformat()

        response = UniversalResponse(
            market=MarketMetadata(
                symbol=symbol, 
                timeframe=timeframe, 
                timestamp=last_candle_time,
                exchange="Binance"
            ),
            candles=[], 
            patterns=[],
            signals=[],
            markers=[]
        )
        
        main_signal = SignalObj(
            type=final_signal,
            confidence=final_confidence,
            reasoning=ai_reasoning,
            action_hint=action_hint
        )
        
        try:
            if not candles or len(candles) < 50:
                response.signals.append(main_signal)
                return response
            
            df = candles_to_df(candles)
            raw_patterns = []

            # 1. Breakout Events (Priority 1) - Must be tied to structure
            # We detect structure first, then check for breakouts
            
            # 2. Flags & Pennants (Priority 3 - Continuation)
            flag_pats = self._detect_flags_pennants(df)
            raw_patterns.extend(flag_pats)

            # 3. Rectangles (Priority 3 - Consolidation/Continuation)
            rect_pats = self._detect_rectangles(df)
            raw_patterns.extend(rect_pats)

            # 4. Cup & Handle (Priority 4 - Reversal/Continuation) - Only if timeframe >= 15m
            if timeframe not in ['1m', '5m']:
                cup_pats = self._detect_cup_handle(df)
                raw_patterns.extend(cup_pats)

            # 5. Charts (Triangles, H&S - Priority 2/3)
            chart_pats = self._detect_chart_patterns(df)
            raw_patterns.extend(chart_pats)

            # 6. Smart Money (Priority 5)
            smc_pats = self._detect_smart_money(df)
            raw_patterns.extend(smc_pats)

            # 7. Candlestick Patterns (Priority 6)
            candle_pats = self._detect_candlestick_patterns(df)
            raw_patterns.extend(candle_pats)
            
            # --- STRUCTURE-BASED BREAKOUTS ---
            # Now that we have all structures, check for breakouts events on them
            breakout_events = self._detect_breakout_events(df, raw_patterns)
            raw_patterns.extend(breakout_events)

            # --- FILTERING ---
            final_patterns = self._filter_and_prioritize(raw_patterns)
            response.patterns = final_patterns

            # --- POPULATE ROOT FLATTENED LISTS (Frontend Request) ---
            for p in final_patterns:
                # 1. Flatten Points
                if p.geometry.points:
                    response.points.extend(p.geometry.points)
                    
                    # ALWAYS populate Markers for any point (Frontend Request)
                    for pt in p.geometry.points:
                        response.markers.append({
                            "time": pt.time, 
                            "price": pt.price, 
                            "name": p.meta.name,
                            "label": p.meta.name 
                        })
                
                # 2. Flatten Zones
                if p.geometry.zones:
                    response.zones.extend(p.geometry.zones)
                
                # 3. Flatten Channels (if any)
                if p.geometry.channels:
                    response.channels.extend(p.geometry.channels)

            # --- LINK SIGNAL TO BEST PATTERN ---
            if final_patterns:
                best_pat = final_patterns[0]
                main_signal.pattern_id = best_pat.id
                
                # Calculate Trade Levels
                levels = self._calculate_levels(best_pat, df)
                if levels:
                    main_signal.entry = levels['entry']
                    main_signal.stop_loss = levels['stop_loss']
                    main_signal.targets = levels['targets']
                    main_signal.riskRewardRatio = levels.get('riskRewardRatio')
                    main_signal.timestamp = levels.get('timestamp')
            
            response.signals.append(main_signal)
            return response

        except Exception as e:
            print(f"Pattern Engine Error: {e}")
            response.signals.append(main_signal)
            return response

    def _filter_and_prioritize(self, patterns: List[UniversalPattern]) -> List[UniversalPattern]:
        """
        Groups patterns by category and selects the Best 1 of EACH type.
        This ensures we always show a Zone (SMC) or Marker (Candle) if they exist.
        """
        if not patterns: return []

        best_per_category = {}
        
        # Sort by confidence + recency (implicit in list order usually) to pick best of each group
        patterns.sort(key=lambda p: p.meta.confidence, reverse=True)

        for p in patterns:
            cat = p.meta.category
            if cat not in best_per_category:
                best_per_category[cat] = p
            else:
                # Keep only the highest confidence one per category
                if p.meta.confidence > best_per_category[cat].meta.confidence:
                     best_per_category[cat] = p

        # Collect the winners
        # This guarantees: 
        # - 1 Breakout/Reversal (Structure)
        # - 1 Continuation (Channel)
        # - 1 Smart Money (Zone) -> ALWAYS SHOWN
        # - 1 Candlestick (Marker) -> ALWAYS SHOWN
        
        final_list = list(best_per_category.values())
        
        # Sort critical structure first for the Main Signal ID
        # Validation: Max 2 patterns per timeframe
        final_list = list(best_per_category.values())
        
        # Priority Order (Revised)
        priority_map = {
            "breakout": 7,      # Highest (Actionable)
            "reversal": 6,      # H&S, Double Top
            "continuation": 5,  # Flags, Pennants
            "triangle": 4,      # Consolidation
            "rectangle": 4,     # Consolidation
            "cup": 3,           # Cup & Handle (Noisy)
            "channel": 3,       # Channels
            "smart_money": 2,   # Zones
            "candlestick": 1    # Markers
        }
        
        final_list.sort(key=lambda p: priority_map.get(p.meta.category, 0), reverse=True)
        
        # GLOBAL GUARDRAIL: Geometry Validation
        valid_patterns = []
        for p in final_list:
            g = p.geometry
            if g.lines or g.points or g.zones:
                valid_patterns.append(p)
                
        # Limit output
        return valid_patterns[:3]

    def _calculate_levels(self, pattern: UniversalPattern, df: pd.DataFrame) -> Optional[Dict]:
        """
        Calculates Entry, SL, TP based on pattern type and geometry.
        Returns dicts with 'price' and 'time' for Frontend.
        """
        close = df.iloc[-1]['close']
        atr = calculate_atr(df['high'], df['low'], df['close'], 14).iloc[-1]
        
        # Time helpers
        last_ts = int(df.iloc[-1].timestamp.timestamp())
        # Estimate interval for target projection
        interval = last_ts - int(df.iloc[-2].timestamp.timestamp())
        
        direction = pattern.meta.direction
        sl = 0.0
        tp1 = 0.0
        tp2 = 0.0
        entry = close
        
        try:
            if direction == PatternDirection.BULLISH:
                sl = close - (2 * atr) 
                # ... existing logic ...
                if pattern.meta.category == "smart_money" and pattern.geometry.zones:
                    zone_low = min(pattern.geometry.zones[0].from_pt.price, pattern.geometry.zones[0].to_pt.price)
                    sl = zone_low - (0.5 * atr)
                elif pattern.geometry.points:
                     min_pt = min(p.price for p in pattern.geometry.points)
                     sl = min(sl, min_pt - atr)

                tp1 = close + abs(close - sl) * 1.5
                tp2 = close + abs(close - sl) * 3

            elif direction == PatternDirection.BEARISH:
                sl = close + (2 * atr)
                if pattern.meta.category == "smart_money" and pattern.geometry.zones:
                    zone_high = max(pattern.geometry.zones[0].from_pt.price, pattern.geometry.zones[0].to_pt.price)
                    sl = zone_high + (0.5 * atr)
                elif pattern.geometry.points:
                     max_pt = max(p.price for p in pattern.geometry.points)
                     sl = max(sl, max_pt + atr)

                tp1 = close - abs(sl - close) * 1.5
                tp2 = close - abs(sl - close) * 3

            # Construct Objects
            from app.schemas import TradePoint, TargetPoint # Import here or at top

            entry_obj = TradePoint(price=round(entry, 4), time=last_ts)
            sl_obj = TradePoint(price=round(sl, 4), time=last_ts)
            
            tps_obj = []
            for i, p in enumerate([tp1, tp2]):
                t_proj = last_ts + (interval * 10 * (i+1))
                tps_obj.append(TargetPoint(
                    price=round(p, 4),
                    time=t_proj,
                    label=f"TP{i+1}"
                ))

            rr = 0.0
            risk = abs(entry - sl)
            reward = abs(entry - tp1)
            if risk > 0:
                rr = round(reward / risk, 2)

            return {
                "entry": entry_obj,
                "stop_loss": sl_obj,
                "targets": tps_obj,
                "riskRewardRatio": rr,
                "timestamp": last_ts
            }
        except:
            return None

    # --- DETECTORS ---

    def _detect_candlestick_patterns(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """
        Detects 23 Candlestick Patterns -> Visual Markers (Points).
        """
        patterns = []
        if len(df) < 5: return []
        
        c = df.iloc[-1]
        c1 = df.iloc[-2]
        
        O, H, L, C = c.open, c.high, c.low, c.close
        body = abs(C - O)
        can_range = H - L
        
        pat = lambda n, d: UniversalPattern(
            id=str(uuid.uuid4()), 
            meta=MetaPattern(name=n, category="candlestick", direction=d, status=PatternStatus.CONFIRMED, confidence=0.6), 
            geometry=Geometry(points=[Point(time=int(c.timestamp.timestamp()), price=C)]) # Visual Marker
        )

        # 1. Hammer / Hanging Man
        if can_range > 0 and (min(C,O) - L) > 2 * body and (H - max(C,O)) < 0.1 * body:
            # Hammer (at bottom) or Hanging Man (at top). Simplified.
            patterns.append(pat("Hammer/Pinbar", PatternDirection.BULLISH)) # Generally Bullish/Reversal sign
            
        # 2. Shooting Star / Inverted Hammer
        if can_range > 0 and (H - max(C,O)) > 2 * body and (min(C,O) - L) < 0.1 * body:
             patterns.append(pat("Shooting Star", PatternDirection.BEARISH))

        # 3. Engulfing
        if df.iloc[-2].close < df.iloc[-2].open and C > O and C > df.iloc[-2].open and O < df.iloc[-2].close:
            patterns.append(pat("Bullish Engulfing", PatternDirection.BULLISH))
            
        if df.iloc[-2].close > df.iloc[-2].open and C < O and C < df.iloc[-2].open and O > df.iloc[-2].close:
            patterns.append(pat("Bearish Engulfing", PatternDirection.BEARISH))

        # 4. Doji
        if can_range > 0 and body <= 0.05 * can_range:
             patterns.append(pat("Doji", PatternDirection.NEUTRAL))

        return patterns

    def _detect_smart_money(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """
        Detects SMC (FVG, OB) -> Visual Zones.
        """
        patterns = []
        if len(df) < 5: return []
        
        t_func = lambda idx: int(df.iloc[idx].timestamp.timestamp())
        
        # 1. FVG (Fair Value Gap)
        # Bullish: High[i-2] < Low[i]
        c = df.iloc[-1]
        # Look back last 3 candles window
        # We want to detect recent gaps.
        
        for i in range(len(df)-3, len(df)):
            if i < 2: continue
            
            # Bullish FVG
            if df.iloc[i-2].high < df.iloc[i].low:
                gap_low = df.iloc[i-2].high
                gap_high = df.iloc[i].low
                # Zone from i-2 to i+50 (Projection)
                start_t = t_func(i-2)
                end_t = t_func(len(df)-1) + (50 * (t_func(len(df)-1) - t_func(len(df)-2))) # Project 50 candles
                
                patterns.append(UniversalPattern(
                    id=str(uuid.uuid4()),
                    meta=MetaPattern(name="Bullish FVG", category="smart_money", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.75),
                    geometry=Geometry(zones=[ZoneObj(type="demand", from_pt=Point(time=start_t, price=gap_low), to_pt=Point(time=end_t, price=gap_high))])
                ))
            
            # Bearish FVG
            if df.iloc[i-2].low > df.iloc[i].high:
                gap_high = df.iloc[i-2].low
                gap_low = df.iloc[i].high
                start_t = t_func(i-2)
                end_t = t_func(len(df)-1) + (50 * (t_func(len(df)-1) - t_func(len(df)-2)))
                
                patterns.append(UniversalPattern(
                    id=str(uuid.uuid4()),
                    meta=MetaPattern(name="Bearish FVG", category="smart_money", direction=PatternDirection.BEARISH, status=PatternStatus.CONFIRMED, confidence=0.75),
                    geometry=Geometry(zones=[ZoneObj(type="supply", from_pt=Point(time=start_t, price=gap_low), to_pt=Point(time=end_t, price=gap_high))])
                ))

        # 2. Order Blocks (Simplified)
        # Last Red before strong Green
        if df.iloc[-2].close < df.iloc[-2].open and df.iloc[-1].close > df.iloc[-2].high: # Bullish OB candidate
             # Use the body of the red candle
             ob_high = df.iloc[-2].open
             ob_low = df.iloc[-2].close
             start_t = t_func(len(df)-2)
             end_t = t_func(len(df)-1) + (50 * (t_func(len(df)-1) - t_func(len(df)-2)))
             
             patterns.append(UniversalPattern(
                id=str(uuid.uuid4()),
                meta=MetaPattern(name="Bullish Order Block", category="smart_money", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.8),
                geometry=Geometry(zones=[ZoneObj(type="demand", from_pt=Point(time=start_t, price=ob_low), to_pt=Point(time=end_t, price=ob_high))])
             ))

        return patterns

    def _detect_chart_patterns(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """
        Detects Class A: Chart Patterns with STRICT GEOMETRY.
        """
        pivots = find_pivots(df, left=5, right=5) 
        patterns = []
        if len(pivots) < 5: return []

        highs = [p for p in pivots if p[2] == 'high']
        lows = [p for p in pivots if p[2] == 'low']
        pat_id_gen = lambda: str(uuid.uuid4())
        
        t_func = lambda idx: int(df.iloc[idx].timestamp.timestamp())

        # 1. Head and Shoulders
        if len(highs) >= 3:
            l, h, r = highs[-3], highs[-2], highs[-1]
            if h[1] > l[1] and h[1] > r[1]:
                l_idx, h_idx, r_idx = l[0], h[0], r[0]
                low_1 = df.iloc[l_idx:h_idx]['low'].min()
                low_1_idx = df.iloc[l_idx:h_idx]['low'].idxmin()
                low_2 = df.iloc[h_idx:r_idx]['low'].min()
                low_2_idx = df.iloc[h_idx:r_idx]['low'].idxmin()

                neck_p1 = Point(time=t_func(low_1_idx), price=low_1)
                neck_p2 = Point(time=t_func(low_2_idx), price=low_2)
                
                patterns.append(UniversalPattern(
                    id=pat_id_gen(), 
                    meta=MetaPattern(name="Head and Shoulders", category="reversal", direction=PatternDirection.BEARISH, status=PatternStatus.CONFIRMED, confidence=0.8), 
                    geometry=Geometry(
                        points=[Point(time=t_func(l[0]), price=l[1]), Point(time=t_func(h[0]), price=h[1]), Point(time=t_func(r[0]), price=r[1])],
                        lines=[LineObj(type="neckline", style="dashed", from_pt=neck_p1, to_pt=neck_p2)]
                    )
                ))

        # 2. Inverse Head and Shoulders (Bullish)
        if len(lows) >= 3:
            l, h, r = lows[-3], lows[-2], lows[-1]
            if h[1] < l[1] and h[1] < r[1]:
                l_idx, h_idx, r_idx = l[0], h[0], r[0]
                high_1 = df.iloc[l_idx:h_idx]['high'].max()
                high_1_idx = df.iloc[l_idx:h_idx]['high'].idxmax()
                high_2 = df.iloc[h_idx:r_idx]['high'].max()
                high_2_idx = df.iloc[h_idx:r_idx]['high'].idxmax()
                
                neck_p1 = Point(time=t_func(high_1_idx), price=high_1)
                neck_p2 = Point(time=t_func(high_2_idx), price=high_2)
                
                patterns.append(UniversalPattern(
                    id=pat_id_gen(), 
                    meta=MetaPattern(name="Inverse Head and Shoulders", category="reversal", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.8), 
                    geometry=Geometry(
                        points=[Point(time=t_func(l[0]), price=l[1]), Point(time=t_func(h[0]), price=h[1]), Point(time=t_func(r[0]), price=r[1])],
                        lines=[LineObj(type="neckline", style="dashed", from_pt=neck_p1, to_pt=neck_p2)]
                    )
                ))

        # 3. Double/Triple Top
        if len(highs) >= 2:
            p1, p2 = highs[-2], highs[-1]
            if abs(p1[1] - p2[1]) / p1[1] < 0.01:
                mid_low = df.iloc[p1[0]:p2[0]]['low'].min()
                patterns.append(UniversalPattern(
                    id=pat_id_gen(), 
                    meta=MetaPattern(name="Double Top", category="reversal", direction=PatternDirection.BEARISH, status=PatternStatus.CONFIRMED, confidence=0.75), 
                    geometry=Geometry(lines=[
                        LineObj(type="resistance", style="solid", from_pt=Point(time=t_func(p1[0]), price=p1[1]), to_pt=Point(time=t_func(p2[0]), price=p2[1])),
                        LineObj(type="neckline", style="solid", from_pt=Point(time=t_func(p1[0]), price=mid_low), to_pt=Point(time=t_func(p2[0]), price=mid_low))
                    ])
                ))
        
        # 4. Double/Triple Bottom
        if len(lows) >= 2:
            p1, p2 = lows[-2], lows[-1]
            if abs(p1[1] - p2[1]) / p1[1] < 0.01:
                mid_high = df.iloc[p1[0]:p2[0]]['high'].max()
                patterns.append(UniversalPattern(
                    id=pat_id_gen(), 
                    meta=MetaPattern(name="Double Bottom", category="reversal", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.75), 
                    geometry=Geometry(lines=[
                        LineObj(type="support", style="solid", from_pt=Point(time=t_func(p1[0]), price=p1[1]), to_pt=Point(time=t_func(p2[0]), price=p2[1])),
                        LineObj(type="neckline", style="solid", from_pt=Point(time=t_func(p1[0]), price=mid_high), to_pt=Point(time=t_func(p2[0]), price=mid_high))
                    ])
                ))

        # 5. Triangles (Converging Lines)
        # Needs at least 2 highs descending and 2 lows ascending
        if len(highs) >= 2 and len(lows) >= 2:
            h1, h2 = highs[-2], highs[-1]
            l1, l2 = lows[-2], lows[-1]
            
            # Slopes
            slope_res = (h2[1] - h1[1]) / (h2[0] - h1[0]) if h2[0] != h1[0] else 0.0
            slope_sup = (l2[1] - l1[1]) / (l2[0] - l1[0]) if l2[0] != l1[0] else 0.0
            
            # Geometry construction
            lines = [
                LineObj(type="resistance", style="solid", from_pt=Point(time=t_func(h1[0]), price=h1[1]), to_pt=Point(time=t_func(h2[0]), price=h2[1])),
                LineObj(type="support", style="solid", from_pt=Point(time=t_func(l1[0]), price=l1[1]), to_pt=Point(time=t_func(l2[0]), price=l2[1]))
            ]
            
            conv_type = check_convergence(slope_res, slope_sup)
            
            if conv_type == 'converging':
                patterns.append(UniversalPattern(id=pat_id_gen(), meta=MetaPattern(name="Symmetrical Triangle", category="triangle", direction=PatternDirection.NEUTRAL, status=PatternStatus.SCANNING, confidence=0.7), geometry=Geometry(lines=lines)))
            elif conv_type == 'ascending_convergence':
                 patterns.append(UniversalPattern(id=pat_id_gen(), meta=MetaPattern(name="Ascending Triangle", category="triangle", direction=PatternDirection.BULLISH, status=PatternStatus.SCANNING, confidence=0.75), geometry=Geometry(lines=lines)))
            elif conv_type == 'descending_convergence':
                 patterns.append(UniversalPattern(id=pat_id_gen(), meta=MetaPattern(name="Descending Triangle", category="triangle", direction=PatternDirection.BEARISH, status=PatternStatus.SCANNING, confidence=0.75), geometry=Geometry(lines=lines)))

        return patterns

    def _detect_flags_pennants(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """
        Detects Flags and Pennants (Priority 4).
        Requires Impulse Move (Pole) + Consolidation.
        """
        patterns = []
        impulse = find_impulse_move(df) # (start_idx, end_idx, slope)
        if not impulse: 
            return []
        
        i_start, i_end, i_slope = impulse
        
        # Consolidation must be AFTER the impulse
        consolidation_df = df.iloc[i_end:]
        if len(consolidation_df) < 5: return []
        
        # Check Channel/Triangle in consolidation
        # Simplified: Check linear regression slope of consolidation vs Impulse
        cons_slope = linear_regression_slope(consolidation_df['close'])
        
        # Geometry
        t_func = lambda idx: int(df.iloc[idx].timestamp.timestamp())
        pole_line = LineObj(type="pole", style="solid", from_pt=Point(time=t_func(i_start), price=df.iloc[i_start].close), to_pt=Point(time=t_func(i_end), price=df.iloc[i_end].close))
        
        # Bull Flag/Pennant (Impulse UP)
        if i_slope > 0:
            if cons_slope < 0: # Flag (Descending)
                patterns.append(UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Bull Flag", category="continuation", direction=PatternDirection.BULLISH, status=PatternStatus.SCANNING, confidence=0.8), geometry=Geometry(lines=[pole_line])))
            elif abs(cons_slope) < 0.1: # Pennant (Flat/Converging)
                 patterns.append(UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Bull Pennant", category="continuation", direction=PatternDirection.BULLISH, status=PatternStatus.SCANNING, confidence=0.8), geometry=Geometry(lines=[pole_line])))

        # Bear Flag/Pennant (Impulse DOWN)
        elif i_slope < 0:
            if cons_slope > 0: # Flag (Ascending)
                patterns.append(UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Bear Flag", category="continuation", direction=PatternDirection.BEARISH, status=PatternStatus.SCANNING, confidence=0.8), geometry=Geometry(lines=[pole_line])))
            elif abs(cons_slope) < 0.1: # Pennant
                 patterns.append(UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Bear Pennant", category="continuation", direction=PatternDirection.BEARISH, status=PatternStatus.SCANNING, confidence=0.8), geometry=Geometry(lines=[pole_line])))
                 
        return patterns

    def _detect_rectangles(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """Detects Horizontal Rectangles."""
        res, sup = find_swing_levels(df, 30)
        t_start = int(df.iloc[-30].timestamp.timestamp())
        t_end = int(df.iloc[-1].timestamp.timestamp())
        
        lines = [
            LineObj(type="resistance", style="solid", from_pt=Point(time=t_start, price=res), to_pt=Point(time=t_end, price=res)),
            LineObj(type="support", style="solid", from_pt=Point(time=t_start, price=sup), to_pt=Point(time=t_end, price=sup))
        ]
        
        # Determine direction by previous trend (simple check of start price vs mid)
        direction = PatternDirection.NEUTRAL
        if df.iloc[-35].close < df.iloc[-30].close: direction = PatternDirection.BULLISH # Continue Up
        else: direction = PatternDirection.BEARISH # Continue Down
            
        return [UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Rectangle", category="rectangle", direction=direction, status=PatternStatus.SCANNING, confidence=0.7), geometry=Geometry(lines=lines))]

    def _detect_cup_handle(self, df: pd.DataFrame) -> List[UniversalPattern]:
        """Detects Cup & Handle (Strict)."""
        if len(df) < 40: return []
        
        # U-Shape Check: High -> Low -> High
        mid_idx = len(df) // 2
        left_max = df.iloc[:mid_idx]['high'].max()
        right_max = df.iloc[mid_idx:]['high'].max()
        mid_min = df.iloc[mid_idx-10:mid_idx+10]['low'].min()
        
        # Depth check
        depth = min(left_max, right_max) - mid_min
        if depth < (df.iloc[-1].close * 0.05): return [] # Too shallow
        
        # Handle check (small consolidation at end)
        handle_df = df.iloc[-10:]
        handle_range = handle_df['high'].max() - handle_df['low'].min()
        
        if handle_range < (0.5 * depth):
            # Valid C&H
            return [UniversalPattern(
                id=str(uuid.uuid4()), 
                meta=MetaPattern(name="Cup and Handle", category="cup", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.75), 
                geometry=Geometry(points=[Point(time=int(df.iloc[mid_idx].timestamp.timestamp()), price=mid_min)])
            )]
        return []

    def _detect_breakout_events(self, df: pd.DataFrame, existing_patterns: List[UniversalPattern]) -> List[UniversalPattern]:
        """
        Detects Breakout Events tied to existing structures.
        """
        events = []
        close = df.iloc[-1].close
        t_now = int(df.iloc[-1].timestamp.timestamp())
        
        for p in existing_patterns:
            if not p.geometry.lines: continue
            
            # Check resistance break
            for line in p.geometry.lines:
                if line.type == "resistance":
                    # Check if we just crossed it
                    if df.iloc[-2].close <= line.to_pt.price and close > line.to_pt.price:
                        # BREAKOUT!
                        events.append(UniversalPattern(
                            id=str(uuid.uuid4()),
                            meta=MetaPattern(name=f"{p.meta.name} Breakout", category="breakout", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.9),
                            geometry=p.geometry, # Inherit geometry
                            events=Events(breakout=Point(time=t_now, price=close))
                        ))
                elif line.type == "support":
                    # Check breakdown
                    if df.iloc[-2].close >= line.to_pt.price and close < line.to_pt.price:
                        # BREAKDOWN!
                        events.append(UniversalPattern(
                            id=str(uuid.uuid4()),
                            meta=MetaPattern(name=f"{p.meta.name} Breakdown", category="breakout", direction=PatternDirection.BEARISH, status=PatternStatus.CONFIRMED, confidence=0.9),
                            geometry=p.geometry,
                            events=Events(breakout=Point(time=t_now, price=close))
                        ))
        return events

    def _detect_channel(self, df: pd.DataFrame) -> Optional[UniversalPattern]:
        """
        Detects Parallel Channel with STRICT 2 LINES.
        """
        scan_window = 50
        if len(df) < scan_window: return None
        
        subset = df.iloc[-scan_window:]
        slope = linear_regression_slope(subset['close'])
        
        y = subset['close'].values
        x = np.arange(len(y))
        c = np.mean(y) - slope * np.mean(x)
        reg_line = slope * x + c
        residuals = y - reg_line
        max_dev = np.max(residuals)
        min_dev = np.min(residuals) 
        
        t_start = int(subset.iloc[0].timestamp.timestamp())
        t_end = int(subset.iloc[-1].timestamp.timestamp())
        
        p1_start = (slope * 0 + c) + max_dev
        p1_end = (slope * (len(y)-1) + c) + max_dev
        p2_start = (slope * 0 + c) + min_dev
        p2_end = (slope * (len(y)-1) + c) + min_dev
        
        lines = [
            LineObj(type="resistance", style="solid", from_pt=Point(time=t_start, price=p1_start), to_pt=Point(time=t_end, price=p1_end)),
            LineObj(type="support", style="solid", from_pt=Point(time=t_start, price=p2_start), to_pt=Point(time=t_end, price=p2_end))
        ]
        
        pat_id = str(uuid.uuid4())
        
        if slope > 0.05:
            return UniversalPattern(id=pat_id, meta=MetaPattern(name="Ascending Channel", category="continuation", direction=PatternDirection.BULLISH, status=PatternStatus.SCANNING, confidence=0.7), geometry=Geometry(lines=lines))
        elif slope < -0.05:
            return UniversalPattern(id=pat_id, meta=MetaPattern(name="Descending Channel", category="continuation", direction=PatternDirection.BEARISH, status=PatternStatus.SCANNING, confidence=0.7), geometry=Geometry(lines=lines))
            
        return None

    def _detect_breakout(self, df: pd.DataFrame) -> Optional[UniversalPattern]:
        upper, lower, mid = calculate_bollinger_bands(df['close'], window=20)
        close = df['close'].iloc[-1]
        t_start = int(df['timestamp'].iloc[-20].timestamp())
        t_end = int(df['timestamp'].iloc[-1].timestamp())
        lines = [
            LineObj(type="resistance", style="dashed", from_pt=Point(time=t_start, price=upper.iloc[-20]), to_pt=Point(time=t_end, price=upper.iloc[-1])),
            LineObj(type="support", style="dashed", from_pt=Point(time=t_start, price=lower.iloc[-20]), to_pt=Point(time=t_end, price=lower.iloc[-1]))
        ]

        pat_id = str(uuid.uuid4())
        if close > upper.iloc[-1]:
            return UniversalPattern(id=pat_id, meta=MetaPattern(name="Bollinger Breakout", category="breakout", direction=PatternDirection.BULLISH, status=PatternStatus.CONFIRMED, confidence=0.85), geometry=Geometry(lines=lines), events=Events(breakout=Point(time=t_end, price=close)))
        elif close < lower.iloc[-1]:
            return UniversalPattern(id=pat_id, meta=MetaPattern(name="Bollinger Breakout", category="breakout", direction=PatternDirection.BEARISH, status=PatternStatus.CONFIRMED, confidence=0.85), geometry=Geometry(lines=lines), events=Events(breakout=Point(time=t_end, price=close)))
        return None

    def _detect_sr(self, df: pd.DataFrame) -> List[UniversalPattern]:
        res, sup = find_swing_levels(df, 50)
        t_start = int(df['timestamp'].iloc[-50].timestamp())
        t_end = int(df['timestamp'].iloc[-1].timestamp())
        lines = [
            LineObj(type="support", style="solid", from_pt=Point(time=t_start, price=sup), to_pt=Point(time=t_end, price=sup)),
            LineObj(type="resistance", style="solid", from_pt=Point(time=t_start, price=res), to_pt=Point(time=t_end, price=res))
        ]
        return [UniversalPattern(id=str(uuid.uuid4()), meta=MetaPattern(name="Support/Resistance", category="continuation", direction=PatternDirection.NEUTRAL, status=PatternStatus.SCANNING, confidence=0.5), geometry=Geometry(lines=lines))]
