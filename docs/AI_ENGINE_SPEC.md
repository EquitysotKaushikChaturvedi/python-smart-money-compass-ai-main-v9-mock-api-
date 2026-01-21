# Smart Money Compass AI – Engine Specification

## Purpose
Smart Money Compass AI is a visual-first chart intelligence system.
- Backend decides what to draw
- Frontend only renders charts
- No text-based analysis
- Everything is visual

## How the System Works (Simple)
1. **Market data (candles)** comes from Binance
2. **Patterns are detected** using price geometry
3. **Core Brain V2** checks structure and timeframe strength
4. **If conditions are strong**, visual trade levels are created
5. **If conditions are weak**, no trade is shown (HOLD)

**HOLD means:**
- No entry arrow
- No targets
- No stop loss

## API Usage
- Existing APIs are used
- No new API endpoints are created
- OpenAI API is used only when user calls `/analyze/ai`
- No automatic AI calls
- Live signals remain fast and free

## Time Handling
- Always uses last completed candle
- Never uses future candles
- **Supported timeframes:**
  - 1m, 3m, 15m, 30m
  - 2H, 6H, 8H, 12H
  - 1D, 1W, 1M

*Example:*
If time is 11:00 and timeframe is 1m → last candle is 10:59

## Pattern Logic
- Patterns are detected using price structure
- Geometry comes first (lines, zones, shapes)
- **Each pattern has a lifecycle:**
  - Scanning
  - Confirmed
  - Invalidated
- Weak patterns are ignored
- Strong patterns are promoted

## Multi-Timeframe Logic
Higher timeframes are more important.

**Priority order:**
`1M > 1W > 1D > 12H > 8H > 6H > 2H > 30m > 15m > 3m > 1m`

Lower timeframe trades must respect higher timeframe structure.

## Trade Logic (Visual Only)
- No `BUY` / `SELL` text
- No signals text
- **Trades are shown visually:**
  - Entry arrow
  - Stop loss line
  - Target lines
- **If no entry arrow exists → HOLD**

## Output Contract
- Output format: **AI JSON v2**
- Visual-only
- Geometry-based
- No explanations
- No advice

## Safety Rules
- No overtrading
- No forced trades
- Risk is controlled
- Clean chart is more important than many signals

## Final Principle
This system does not predict the market.
It shows high-probability structures visually and lets the trader decide.
