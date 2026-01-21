"""
Pattern Models Module
---------------------
This file defines the strict data contracts for the Pattern Detection Layer.
It ensures that the output JSON exactly matches the specific front-end requirements.

Why this file exists:
- To enforce type safety for the new Pattern Overlay.
- To guarantee the API response structure never drifts from the design.

Does this affect trading?
- NO. This is purely for data formatting and validation.
"""

from typing import List, Optional, Literal
from pydantic import BaseModel
from datetime import datetime
from app.schemas import SignalType

class PatternDetails(BaseModel):
    name: Literal["Breakout", "Wedge", "Channel", "SupportResistance", "None"]
    direction: Literal["UP", "DOWN", "NEUTRAL"]
    status: Literal["active", "invalidated"]

class TradeLevels(BaseModel):
    entry: Optional[float] = None
    stop_loss: Optional[float] = None
    targets: List[float] = []

class SignalDetails(BaseModel):
    action: Literal["BUY", "SELL", "HOLD"]
    confidence: float

class AIInsight(BaseModel):
    summary: str
    risk_note: str

class PatternOverlayOutput(BaseModel):
    """
    Final Output Schema for the Pattern Layer.
    Must match the design document EXACTLY.
    """
    symbol: str
    timeframe: str
    
    pattern: PatternDetails
    levels: TradeLevels
    signal: SignalDetails
    ai_insight: AIInsight
    
    update_type: Literal["new", "update", "invalidate"]
    timestamp: str 
