"""
File: schemas.py
Role: Data Contracts & Type Definitions
---------------------------------------
1. Defines Universal JSON Structure (Output Contract).
2. Enforces strict Geometry types (Points, Lines, Zones).
3. Validates Input Candles and Requests.
4. Manages Enums (SignalType, PatternDirection).
"""
from enum import Enum
from typing import List, Optional, Dict, Any, Literal, Union
from pydantic import BaseModel, Field, ConfigDict
from datetime import datetime
from app.schemas_v2 import AIResponseV2

# --- NEW HELPERS FOR FRONTEND (V2 Style in V1) ---
class TradePoint(BaseModel):
    price: float
    time: int = 0
    
class TargetPoint(BaseModel):
    price: float
    time: int = 0
    label: str = "TP"

# --- ENUMS ---
class SignalType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"

class PatternDirection(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"

class PatternStatus(str, Enum):
    SCANNING = "SCANNING"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"

# --- CORE DATA ---
class Candle(BaseModel):
    timestamp: datetime
    open: float = Field(..., gt=0)
    high: float = Field(..., gt=0)
    low: float = Field(..., gt=0)
    close: float = Field(..., gt=0)
    volume: float = Field(..., ge=0)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class AgentSignal(BaseModel):
    signal: SignalType
    confidence: float = Field(..., ge=0.0, le=1.0)
    agent_name: str
    metadata: Dict[str, Any] = {}

class UserContext(BaseModel):
    has_position: bool = False
    buy_price: Optional[float] = None

class AnalysisRequest(BaseModel):
    symbol: str
    timeframe: str
    candles: List[Candle]
    user_context: Optional[UserContext] = None

# --- UNIVERSAL PATTERN OBJECT ---

class Point(BaseModel):
    time: int # Unix timestamp in seconds
    price: float

class MetaPattern(BaseModel):
    name: str # "Bull Flag", "Head and Shoulders", etc.
    category: Literal["reversal", "continuation", "breakout", "candlestick", "smart_money", "triangle", "rectangle", "cup"]
    direction: PatternDirection
    status: PatternStatus
    confidence: float

class LineObj(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    
    type: Literal["trendline", "neckline", "support", "resistance", "pole"]
    style: Literal["solid", "dashed"]
    from_pt: Point = Field(..., alias="from")
    to_pt: Point = Field(..., alias="to")

class ChannelObj(BaseModel):
    type: Literal["parallel"] = "parallel"
    upper: List[Point]
    lower: List[Point]

class ZoneObj(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    type: Literal["supply", "demand", "accumulation", "distribution"]
    from_pt: Point = Field(..., alias="from")
    to_pt: Point = Field(..., alias="to")

class Geometry(BaseModel):
    points: List[Point] = []
    lines: List[LineObj] = []
    channels: List[ChannelObj] = []
    zones: List[ZoneObj] = []

class Events(BaseModel):
    breakout: Optional[Point] = None

class UniversalPattern(BaseModel):
    id: str
    meta: MetaPattern
    geometry: Geometry
    events: Events = Events()

# --- OPTIONAL SIGNAL OBJECT ---
class SignalObj(BaseModel):
    pattern_id: Optional[str] = None
    type: SignalType
    confidence: float
    # Union allows both old float format and new object format
    entry: Optional[Union[float, TradePoint]] = None
    stop_loss: Optional[Union[float, TradePoint]] = None
    targets: Optional[Union[List[float], List[TargetPoint]]] = None
    
    # New requested fields
    riskRewardRatio: Optional[float] = None
    timestamp: Optional[int] = None
    
    reasoning: Optional[str] = None # Added for UI display
    action_hint: Optional[str] = None # Added for UI display

# --- UNIVERSAL JSON STRUCTURE ---

class MarketMetadata(BaseModel):
    symbol: str
    timeframe: str
    exchange: str = "Binance"
    timestamp: str 

class UniversalResponse(BaseModel):
    market: MarketMetadata
    candles: List[Candle] = [] 
    patterns: List[UniversalPattern] = []
    signals: List[SignalObj] = []
    
    # Explicit lists requested by frontend
    markers: List[Any] = []
    points: List[Any] = []
    channels: List[Any] = []
    zones: List[Any] = []
    
    visual_analysis: Optional[AIResponseV2] = None # V2 Embedding (Visual Only) 

# Alias for compatibility 
UnifiedResponse = UniversalResponse

# --- INTERNAL ANALYSIS RESPONSE (BRAIN Output) ---
class AnalysisResponse(BaseModel):
    signal: SignalType
    confidence: float
    symbol: str
    timeframe: str
    reasoning: str
    action_hint: str = "No specific action."
    agent_signals: List[AgentSignal]
    indicators: Dict[str, Any]
    timestamp: str
