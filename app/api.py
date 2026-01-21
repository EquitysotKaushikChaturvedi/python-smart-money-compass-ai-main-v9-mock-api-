"""
File: api.py
Role: Public Interface & External Data Feeder
---------------------------------------------
1. Serves /signal/latest (Cached JSON from Redis).
2. Triggers /analyze/ai (Optional AI Validator).
3. Ingests Live Data via /feed/candle (Internal Only).
4. Provides System Health & Metadata.
"""

from fastapi import APIRouter, HTTPException, Depends, Query, BackgroundTasks
from typing import List, Optional
import json

from app.schemas import (
    AnalysisRequest, UniversalResponse, Candle, SignalType, UserContext, 
    MarketMetadata, SignalObj, UniversalPattern, MetaPattern, Geometry, 
    Point, LineObj, ZoneObj, PatternDirection, PatternStatus
)
from app.schemas_v2 import AIResponseV2
from app.engine.core_brain_v2 import CoreBrainV2
from app.engine.signal_engine import engine
from app.modules.scaling import redis_client
from app.modules.controller import mtf_controller

router = APIRouter()

# ==============================================================================
# SECTION 0: INTERNAL DATA INGESTION (DO NOT USE MANUALLY)
# Required for "Live Signal" to work.
# ==============================================================================

@router.post("/feed/history")
async def feed_history(request: AnalysisRequest):
    """
    INTERNAL: Ingest bulk history (Startup Phase).
    """
    if not request.candles:
         return {"status": "ignored", "reason": "empty"}
         
    # Convert Pydantic candles to dicts with ISO timestamps
    c_dicts = []
    for c in request.candles:
        d = c.dict()
        if hasattr(d['timestamp'], 'isoformat'):
            d['timestamp'] = d['timestamp'].isoformat()
        c_dicts.append(d)
    await mtf_controller.set_history(request.symbol, request.timeframe, c_dicts)
    return {"status": "ok", "count": len(c_dicts)}

@router.post("/feed/candle", response_model=dict)
async def feed_candle(request: AnalysisRequest, background_tasks: BackgroundTasks):
    """
    INTERNAL: Ingest single live candle -> Trigger Background Analysis (Brain Only).
    """
    if not request.candles:
         raise HTTPException(status_code=400, detail="No candle")
         
    # Take the LAST candle (Live)
    last_c = request.candles[-1].dict()
    if hasattr(last_c['timestamp'], 'isoformat'):
        last_c['timestamp'] = last_c['timestamp'].isoformat()
    
    # Trigger Worker
    from app.worker import process_new_candle
    background_tasks.add_task(process_new_candle, request.symbol, request.timeframe, last_c)
    
    return {
        "status": "queued",
        "signal": {
            "reasoning": "Processing in background..."
        }
    }

# ==============================================================================
# SECTION 1: PUBLIC USER APIs (Requested List)
# ==============================================================================

# 1. Test "Live Signal" (Fast & Free)
@router.get("/signal/latest", response_model=UniversalResponse, response_model_exclude_none=True)
async def get_latest_signal_cached(
    symbol: str = Query(..., description="Symbol e.g. BTCUSDT"),
    timeframe: str = Query("5m", description="Timeframe e.g. 5m")
):
    """
    Goal: Check if the "Brain" is running.
    Method: GET
    Expected Result: JSON with "signals": [...] and status: 200.
    """
    from app.utils.helpers import create_safe_fallback_response, logger
    
    # Normalize Timeframe (Binance uses '1w', User sends '1W')
    if timeframe == "1W":
        timeframe = "1w"

    key = f"signal:latest:{symbol.upper()}:{timeframe}"
    
    try:
        raw_json = await redis_client.get(key)
    except Exception as e:
        logger.error(f"REDIS FAILURE: {e}")
        return _safe_response(symbol, timeframe, "Infrastructure Failure")
    
    if not raw_json:
        return _safe_response(symbol, timeframe, "System Warming Up...")
    
    try:
        return UniversalResponse(**json.loads(raw_json))
    except Exception as e:
        logger.error(f"DATA CORRUPTION: {e}")
        return _safe_response(symbol, timeframe, "Data Corrupted")

def _safe_response(symbol, timeframe, reason):
    # Quick helper for safe response
    return UniversalResponse(
        market=MarketMetadata(symbol=symbol, timeframe=timeframe, timestamp=""),
        signals=[SignalObj(type=SignalType.HOLD, confidence=0.0, reasoning=reason)],
        patterns=[]
    )


# 2. Test "AI Analysis" (Slow & Paid)
@router.post("/analyze/ai", response_model=UniversalResponse, response_model_exclude_none=True)
async def trigger_ai_analysis(
    symbol: str = Query(...), 
    timeframe: str = Query(...)
):
    """
    Goal: Check if OpenAI is connected.
    Method: POST
    Expected Result: JSON with "reasoning": "The market is...".
    """
    # Normalize Timeframe (Binance uses '1w', User sends '1W')
    if timeframe == "1W":
        timeframe = "1w"

    # 1. Fetch existing 'Brain Only' signal
    key = f"signal:latest:{symbol.upper()}:{timeframe}"
    try:
        raw_json = await redis_client.get(key)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Redis Error: {e}")

    if not raw_json:
        raise HTTPException(status_code=404, detail="No signal found. Wait for a candle to close.")

    # 2. Validation: Brain must be valid
    try:
        data = json.loads(raw_json)
        response = UniversalResponse(**data)
    except:
        raise HTTPException(status_code=500, detail="Cached data corruption")

    try:
        if not response.signals:
             raise HTTPException(status_code=400, detail="Invalid signal state (No signals)")
        
        main_sig = response.signals[0]
        best_pattern = response.patterns[0] if response.patterns else None
        
        # 4. RUN AI ADVISOR (Final Authority)
        from app.engine.llm import AIAdvisor
        advisor = AIAdvisor()
        
        # Get Decision
        decision = await advisor.validate_signal(response, pattern=best_pattern)
        
        # === OVERRIDE LOGIC ===
        # Rule 1: Apply Final Decision
        final_sig = SignalType(decision.get("final_signal", "HOLD"))
        final_conf = float(decision.get("final_confidence", 0.0))
        
        # Rule 2: If Rejected or Vetoed to HOLD -> STRICT PROTOCOL (Structure Only)
        if not decision.get("approval", False) or final_sig == SignalType.HOLD:
             # STRUCTURAL HOLD: Emit signal for frontend markers, but NO Trade Levels.
             main_sig.type = SignalType.HOLD
             main_sig.confidence = 0.0
             main_sig.reasoning = decision.get("reasoning", "AI Safety Veto")
             main_sig.action_hint = decision.get("action_hint", "Wait and Watch")
             
             # STRICT SAFETY: Ensure trade fields are None
             # We KEEP main_sig.entry as the "Anchor Point" for the marker.
             # main_sig.entry = None  <-- REMOVED (Keep Anchor)
             main_sig.stop_loss = None
             main_sig.targets = None
        else:
             # APPROVED: Update the signal object with new AI wisdom
             main_sig.type = final_sig
             main_sig.confidence = final_conf
             
             # Rule 3: Inject Simple English Reasoning (User Experience)
             main_sig.reasoning = decision.get("reasoning", "")
             main_sig.action_hint = decision.get("action_hint", "")

        # 6. RUN VISUAL INTELLIGENCE V2 (Internal Only)
        # This is strictly additive. It does NOT modify main_sig or V1 response.
        try:
            brain_v2 = CoreBrainV2()
            visual_data = await brain_v2.analyze(symbol, timeframe)
            response.visual_analysis = visual_data
        except Exception as e:
            print(f"V2 VISUAL BRAIN ERROR (Non-Critical): {e}")
            # Do not fail the request if V2 fails
            response.visual_analysis = None

        # Save back to Redis (The AI has spoken)
        final_output = response.dict(exclude_none=True)
        await redis_client.set(key, json.dumps(final_output, default=str))
        
        return response

    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"CRITICAL API ERROR: {e}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")




# ==============================================================================
# SECTION 1.5: VISUAL INTELLIGENCE V2 (Core Brain)
# Internal Integration Only. No public endpoint.
# ==============================================================================

# 3. Test "Add New Coin" (Dynamic)
@router.post("/market/subscribe")
async def subscribe_symbol(symbol: str = Query(..., description="Symbol to add e.g. DOGEUSDT")):
    """
    Goal: Check if you can add a new coin (e.g. DOGE).
    Method: POST
    Expected Result: {"status": "ok", "message": "DOGEUSDT added..."}.
    """
    symbol = symbol.upper()
    await redis_client.add_symbol(symbol)
    await redis_client.publish_reload() 
    return {"status": "ok", "message": f"{symbol} added. Reloading ingestion..."}


# 4. Test "Active List"
@router.get("/market/active/v2", response_model=List[dict])
async def get_active_list_v2():
    """
    Goal: specific check to see if DOGE was really added.
    Method: GET
    Expected Result: ["BTCUSDT", ..., "DOGEUSDT"].
    """
    symbols = await redis_client.get_active_symbols()
    # Generate temporary stable IDs based on index
    return [{"id": i+1, "symbol": sym} for i, sym in enumerate(symbols)]


# -----------------------------------------------------
# DEBUG API: Pattern Mocker (For Frontend Testing)
# -----------------------------------------------------
@router.get("/debug/pattern/{name}", response_model=UniversalResponse, response_model_exclude_none=True)
async def get_debug_pattern(name: str):
    """
    Mock API to force exact pattern geometeries.
    Options: 'double_top', 'double_bottom', 'head_shoulders', 'triangle_asc', 
    'triangle_sym', 'flag_bull', 'rectangle', 'wedge_rise'
    """
    import uuid
    from datetime import datetime, timedelta, timezone
    
    # Base Time (IST)
    IST = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(IST)
    t_base = int(now.timestamp())
    
    # Helper to clean time
    def t(minutes_algo):
        return t_base - (minutes_algo * 60)

    # Base Response
    resp = UniversalResponse(
        market=MarketMetadata(symbol="DEBUG-USDT", timeframe="5m", timestamp=now.isoformat(), exchange="Mock"),
        signals=[SignalObj(type=SignalType.HOLD, confidence=0.0, reasoning="Debug View", action_hint="Testing Geometry")],
        patterns=[],
        zones=[],
        markers=[]
    )
    
    # Geometry Builders
    lines = []
    zones = []
    p_name = "Unknown"
    
    if name == "double_top":
        p_name = "Double Top"
        lines = [
            LineObj(type="resistance", style="solid", from_pt=Point(time=t(60), price=50000), to_pt=Point(time=t(20), price=50000)),
            LineObj(type="neckline", style="solid", from_pt=Point(time=t(60), price=49000), to_pt=Point(time=t(20), price=49000))
        ]
    elif name == "rectangle":
        p_name = "Rectangle"
        lines = [
            LineObj(type="resistance", style="solid", from_pt=Point(time=t(100), price=50500), to_pt=Point(time=t(0), price=50500)),
            LineObj(type="support", style="solid", from_pt=Point(time=t(100), price=49500), to_pt=Point(time=t(0), price=49500))
        ]
    elif name == "triangle_asc":
        p_name = "Ascending Triangle"
        lines = [
            LineObj(type="resistance", style="solid", from_pt=Point(time=t(100), price=50000), to_pt=Point(time=t(0), price=50000)), # Flat Top
            LineObj(type="support", style="solid", from_pt=Point(time=t(100), price=48000), to_pt=Point(time=t(0), price=49800))   # Rising Bottom
        ]
    elif name == "flag_bull":
        p_name = "Bull Flag"
        # Pole
        lines.append(LineObj(type="pole", style="solid", from_pt=Point(time=t(120), price=45000), to_pt=Point(time=t(100), price=50000)))
        # Channel
        lines.append(LineObj(type="resistance", style="solid", from_pt=Point(time=t(100), price=50000), to_pt=Point(time=t(60), price=49000)))
        lines.append(LineObj(type="support", style="solid", from_pt=Point(time=t(100), price=49500), to_pt=Point(time=t(60), price=48500)))

    # Construct Pattern Object
    pat = UniversalPattern(
        id=str(uuid.uuid4()),
        meta=MetaPattern(name=p_name, category="reversal", direction=PatternDirection.NEUTRAL, status=PatternStatus.CONFIRMED, confidence=0.9),
        geometry=Geometry(lines=lines, zones=zones)
    )
    
    resp.patterns.append(pat)
    return resp


@router.get("/health")
def health_check():
    """
    Goal: Check version.
    Method: GET
    Expected Result: {"status": "ok", "version": "v2.0_AI_ENABLED"}.
    """
    return {"status": "ok", "service": "AI Signal Engine", "version": "v2.0_AI_ENABLED"}
