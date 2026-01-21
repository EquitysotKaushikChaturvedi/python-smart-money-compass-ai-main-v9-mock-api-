"""
File: schemas_v2.py
Purpose: STRICT AI JSON v2 Models (Visual-Only)
Design Guarantees:
1. No text reasoning.
2. No Action Hints.
3. No BUY/SELL Enums.
4. Pure Geometry and Visuals.
"""

from typing import List, Optional, Literal, Dict, Any, Union
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum

# --- ENUMS (STRICTLY VISUAL / INTERNAL STATUS) ---
# Note: These describe the SHAPE, not the SIGNAL.

class PatternDirection(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"

class PatternStatus(str, Enum):
    SCANNING = "SCANNING"       # Weak, forming
    CONFIRMED = "CONFIRMED"     # Strong, valid
    INVALIDATED = "INVALIDATED" # Failed structure

class MarkerType(str, Enum):
    ARROW_UP = "arrow_up"
    ARROW_DOWN = "arrow_down"
    DOT = "dot"
    EXIT_CROSS = "exit_cross"

class ShapeType(str, Enum):
    TRIANGLE = "triangle"
    WEDGE = "wedge"
    RECTANGLE = "rectangle"
    HEAD_AND_SHOULDERS = "head_and_shoulders"
    CUP_HANDLE = "cup_handle" # Added cup handle support

# --- CORE GEOMETRY ---

class Point(BaseModel):
    time: int # Unix timestamp
    price: float

class LineObj(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    type: Literal["support", "resistance", "neckline", "trendline", "pole"]
    style: Literal["solid", "dashed", "dotted"] = "solid"
    color: Optional[str] = None # Hex code allowed for engine overrides
    from_pt: Point = Field(..., alias="from")
    to_pt: Point = Field(..., alias="to")

class ZoneObj(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    type: Literal["supply", "demand", "fvg", "order_block"]
    from_pt: Point = Field(..., alias="from")
    to_pt: Point = Field(..., alias="to")
    color: Optional[str] = None

class ShapeObj(BaseModel):
    type: ShapeType
    points: List[Point]
    color: Optional[str] = None

class Geometry(BaseModel):
    lines: List[LineObj] = []
    shapes: List[ShapeObj] = []
    zones: List[ZoneObj] = []
    points: List[Point] = [] # Standalone points (e.g. pivot highs)

# --- TRADING PLAN (VISUAL ONLY) ---

class EntryMarker(BaseModel):
    time: int
    price: float
    type: MarkerType # implied direction
    color: str

class StopLoss(BaseModel):
    price: float
    style: str = "solid"
    color: str = "#FF0000"
    label: str = "SL" # Label text allowed (e.g. "Structural SL")

class Target(BaseModel):
    price: float
    style: str = "dashed"
    color: str = "#00FF00"
    label: str = "TP"
    projection_to: Optional[int] = None # Time projection

class TradePlan(BaseModel):
    # If entry_marker is None -> HOLD
    entry: Optional[EntryMarker] = None 
    stop_loss: Optional[StopLoss] = None
    targets: List[Target] = []

# --- PATTERNS ---

class MetaPattern(BaseModel):
    name: str # e.g. "Double Top"
    direction: PatternDirection
    status: PatternStatus
    confidence: float # 0.0 to 1.0
    timestamp: Optional[int] = None # Detection time

class Pattern(BaseModel):
    pattern_id: str
    global_pattern_id: Optional[str] = None # Link to higher timeframe
    meta: MetaPattern
    geometry: Geometry
    trade_plan: Optional[TradePlan] = None # Specific plan for this pattern
    priority: int = 0 # Visual z-index or relevance

class GlobalPattern(BaseModel):
    global_pattern_id: str
    name: str
    direction: PatternDirection
    origin_timeframe: str # "1h", "4h"
    confidence: float
    targets: List[Target] = [] # Major targets that apply globally

# --- VISUAL LAYERS (Organization) ---

class VisualLayers(BaseModel):
    patterns: bool = True
    targets: bool = True
    stop_loss: bool = True
    zones: bool = True
    volume: bool = True

# --- ROOT OBJECTS ---

class Candle(BaseModel):
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: float

class MarketContext(BaseModel):
    symbol: str
    exchange: str
    timeframe: str
    timestamp: str # ISO string
    timezone: str = "UTC"

class Summary(BaseModel):
    # Pure categorization, no reasoning text
    bullish_patterns: List[str] = []
    bearish_patterns: List[str] = []
    neutral_patterns: List[str] = []

class MetaInfo(BaseModel):
    engine: str = "Core Brain V2"
    version: str = "2.0.0"
    latency_ms: int = 0

class AIResponseV2(BaseModel):
    version: str = "v2"
    market: MarketContext
    market: MarketContext
    candles: List[Candle] = []
    global_patterns: List[GlobalPattern] = []
    patterns: List[Pattern] = []
    visual_layers: VisualLayers = VisualLayers()
    summary: Summary = Summary()
    meta: MetaInfo = MetaInfo()
