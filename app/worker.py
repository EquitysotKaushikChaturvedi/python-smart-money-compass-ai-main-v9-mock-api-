"""
File: worker.py
Role: The Orchestrator (Background Worker)
------------------------------------------
Pipeline:
1. Ingests Candle (Live Data)
2. Detects Patterns (Geometry via PatternEngine)
3. Scores Signals (Logic via SignalEngine, 0-100 Score)
4. Checks Safety (Cooldowns via QualityGate)
5. Publishes to Redis (JSON)
"""

from app.engine.signal_engine import engine
from app.modules.quality import quality_gate
from app.modules.controller import mtf_controller
from app.modules.scaling import redis_client
from app.schemas import Candle, SignalType, UniversalResponse
from datetime import datetime, timedelta
import json
import asyncio

async def process_new_candle(symbol: str, timeframe: str, candle_data: dict):
    """
    Main pipeline for the Background Worker.
    Triggered when a new candle closes.
    """
    # 1. Push candle to Redis (Controller)
    await mtf_controller.add_candle(symbol, timeframe, candle_data)
    
    # 2. Load full history for this timeframe
    history = await mtf_controller.get_history(symbol, timeframe)
    
    if len(history) < 20: 
        return

    # 3. Load HTF History (Context) - Step 9
    htf = quality_gate.htf_mapping.get(timeframe)
    htf_candles = []
    if htf:
        htf_candles = await mtf_controller.get_history(symbol, htf)

    # 4. Detect Patterns First (Step 3: Pattern Layer)
    from app.patterns.pattern_engine import PatternEngine
    pattern_engine = PatternEngine()
    
    # Initialize with HOLD/Zero to get pure geometry first
    final_response: UniversalResponse = pattern_engine.analyze_pattern(
        candles=history,
        symbol=symbol,
        timeframe=timeframe,
        final_signal=SignalType.HOLD,
        final_confidence=0.0,
        ai_reasoning="Analyzing..."
    )
    
    patterns = final_response.patterns

    # 5. Score & Decide (Step 3: Signal Layer / Step 5: Scoring)
    logic_result = engine.analyze(
        candles=history, 
        patterns=patterns, 
        symbol=symbol, 
        timeframe=timeframe, 
        htf_candles=htf_candles
    )
    
    sig_type = logic_result["signal"]
    confidence = logic_result["confidence"]
    reasoning = logic_result["reasoning"]

    # 6. Apply Cooldown (Step 6/7 Safety)
    # Using quality_gate internal check for convenience, ignoring type strictness of .process()
    is_cooldown = await quality_gate._check_cooldown(symbol, timeframe)
    if is_cooldown and sig_type != SignalType.HOLD:
        sig_type = SignalType.HOLD
        reasoning += " [Cooldown Active]"
        # Lower confidence/score visually
        confidence = 0.0

    # 7. Construct Final Output (Step 7: Fix Hold Logic)
    main_sig = final_response.signals[0]
    
    if sig_type == SignalType.HOLD:
        # STRUCTURAL HOLD: Emit signal for frontend markers.
        # We provide 'entry' as an ANCHOR point (Price/Time) so frontend knows WHERE to draw the icon.
        # But we keep SL/TP as None to ensure no trade lines are drawn.
        main_sig.type = SignalType.HOLD
        main_sig.confidence = 0.0
        main_sig.reasoning = reasoning
        main_sig.action_hint = "Wait and Watch."
        
        # ANCHOR POINT (For Marker Position)
        from app.schemas import TradePoint
        import pandas as pd
        
        # Ensure timestamp is integer (Unix seconds)
        ts_val = candle_data['timestamp']
        if isinstance(ts_val, str):
            ts_val = int(pd.Timestamp(ts_val).timestamp())
        
        main_sig.entry = TradePoint(
            price=candle_data['close'], 
            time=ts_val
        )
        
        # STRICT SAFETY: No Trade Lines
        main_sig.stop_loss = None
        main_sig.targets = None
        
    else:
        # CONFIRMED BUY/SELL
        main_sig.type = sig_type
        main_sig.confidence = confidence
        main_sig.reasoning = reasoning
        main_sig.action_hint = "Trade Confirmed."
        
        # Update Cooldown
        await quality_gate._update_cooldown(symbol, timeframe)
    
    # 8. Cache & Log
    # Exclude None to remove empty trade fields for HOLD
    final_output = final_response.dict(exclude_none=True)
    
    _log_terminal_output(symbol, timeframe, candle_data, final_response)

    try:
        cache_key = f"signal:latest:{symbol}:{timeframe}"
        cache_value = json.dumps(final_output, default=str)
        await redis_client.set(cache_key, cache_value)
    except Exception as redis_error:
        print(f"[ERROR] Redis Error: {redis_error}") 

def _log_terminal_output(symbol: str, timeframe: str, candle: dict, response: UniversalResponse):
    """
    Prints a professional trading terminal style log.
    """
    import shutil
    try:
        width = min(shutil.get_terminal_size((50, 20)).columns, 70) 
    except:
        width = 50
    sep = "=" * width
    
    if not response.signals: return

    main_sig = response.signals[0]
    pat_summary = "None"
    if response.patterns:
        p = response.patterns[0]
        pat_summary = f"{p.meta.name} ({p.meta.direction.value}) [Score: {int(main_sig.confidence * 100)}]"
    
    c_close = float(candle.get('close', 0))
    
    print(f"\n{sep}")
    print(f"[{symbol} {timeframe}] Close: {c_close:.2f} | {main_sig.type.value}")
    print(f"{sep}")
    print(f"Pattern: {pat_summary}")
    print(f"Reason:  {main_sig.reasoning}")
    print(f"{sep}\n")

