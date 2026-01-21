"""
Pattern Utils Module
--------------------
This file contains PURE MATHEMATICAL helpers for pattern detection.
It uses pandas and numpy to calculate technical levels.

Why this file exists:
- To isolate math logic from decision logic.
- To ensure calculations are deterministic (same input = same output).

Rules:
- NO AI calls.
- NO trading decisions.
- Pure Math only.
"""

import pandas as pd
import numpy as np
from typing import Tuple, List, Optional
from app.schemas import Candle

def candles_to_df(candles: List[Candle]) -> pd.DataFrame:
    """Converts a list of Candle objects to a sorted DataFrame."""
    data = [c.dict() for c in candles]
    df = pd.DataFrame(data)
    # Ensure numeric columns
    cols = ['open', 'high', 'low', 'close', 'volume']
    for col in cols:
        df[col] = pd.to_numeric(df[col])
    
    # Sort just in case
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp']) # Ensure it is datetime
        df = df.sort_values('timestamp')
        
    return df

def linear_regression_slope(series: pd.Series) -> float:
    """Calculates the slope of a linear regression line over the series."""
    y = series.values
    x = np.arange(len(y))
    if len(y) < 2:
        return 0.0
    
    # A = [x, 1]
    A = np.vstack([x, np.ones(len(x))]).T
    m, c = np.linalg.lstsq(A, y, rcond=None)[0]
    return m

def find_swing_levels(df: pd.DataFrame, window: int = 50) -> Tuple[float, float]:
    """Returns (Resistance High, Support Low) over the window."""
    recent = df.iloc[-window:]
    resistance = recent['high'].max()
    support = recent['low'].min()
    return resistance, support

def find_pivots(df: pd.DataFrame, left: int = 5, right: int = 5) -> List[Tuple[int, float, str]]:
    """
    Finds High/Low pivots (ZigZag).
    Returns list of (index, price, type='high'|'low').
    Used for H&S, Double Top, etc.
    """
    pivots = []
    prices = df['close'].values # Use close for stricter patterns, or high/low for loose
    
    for i in range(left, len(prices) - right):
        window = prices[i-left:i+right+1]
        center = prices[i]
        
        # Check High
        if center == max(window):
            pivots.append((i, center, 'high'))
        # Check Low
        elif center == min(window):
            pivots.append((i, center, 'low'))
            
    return pivots


def find_impulse_move(df: pd.DataFrame, min_bars: int = 3, min_change_pct: float = 0.03) -> Optional[Tuple[int, int, float]]:
    """
    Finds a strong impulse move (the Pole) ending near the end of the DF.
    Returns (start_idx, end_idx, slope) or None.
    Used for Flags/Pennants.
    """
    # Look at the chunk before the potential flag (last 10-20 bars)
    # Simplified: finding the steepest segment of at least min_bars
    close = df['close'].values
    
    # Scan backwards from window offset (assuming flag is typically last 10-15 bars)
    # We look for impulse in range [-40:-10] roughly
    search_end = len(df) - 10 
    if search_end < min_bars: return None
    
    best_impulse = None
    max_slope = 0.0
    
    for i in range(max(0, search_end - 60), search_end):
        for j in range(i + min_bars, search_end + 1):
             change = (close[j] - close[i]) / close[i]
             if abs(change) > min_change_pct:
                 # Check consistency of move (not too choppy)
                 slope = (close[j] - close[i]) / (j - i)
                 # Prefer Stteper, OR Same Steepness but Longer
                 if abs(slope) > abs(max_slope) or (abs(slope) >= abs(max_slope) and (j-i) > (0 if not best_impulse else (best_impulse[1]-best_impulse[0]))):
                     max_slope = slope
                     best_impulse = (i, j, slope)
                     
    return best_impulse

def is_horizontal(slope: float, threshold: float = 0.1) -> bool:
    """True if slope is close to zero."""
    return abs(slope) < threshold

def check_convergence(slope1: float, slope2: float) -> str:
    """
    Returns 'converging', 'diverging', 'parallel' or 'none'.
    slope1: Upper Line (Resistance) -> Should be negative for pennant/sym triangle
    slope2: Lower Line (Support) -> Should be positive
    """
    # Parallel
    if abs(slope1 - slope2) < 0.1: return 'parallel'
    
    # Converging: Upper goes down, Lower goes up
    # Or Upper goes down steeper than Lower goes down (Falling Wedge)
    # Here strictly for Triangles/Pennants:
    if slope1 < 0 and slope2 > 0: return 'converging'
    
    # Ascending Triangle: Top flat (~0), Bottom Rising (>0)
    if is_horizontal(slope1) and slope2 > 0.1: return 'ascending_convergence'
    
    # Descending Triangle: Top Falling (<0), Bottom Flat (~0)
    if slope1 < -0.1 and is_horizontal(slope2): return 'descending_convergence'
    
    return 'none'

