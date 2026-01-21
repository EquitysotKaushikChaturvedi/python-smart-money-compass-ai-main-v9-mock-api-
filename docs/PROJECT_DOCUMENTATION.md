# Smart Money Compass AI - Consolidated Documentation

## Table of Contents
1. [AI Engine Specification](#ai-engine-specification)
2. [Project Readme](#project-readme)
3. [Frontend Developer Cheat Sheet](#frontend-developer-cheat-sheet)

---

# AI Engine Specification
*(Source: AI_ENGINE_SPEC.md)*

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
- **HOLD Logic (Structured):**
  - If signal is `HOLD`, the `signals` list contains 1 Object.
  - `entry`, `stop_loss`, `targets` are strictly `null`.
  - Frontend shows "Wait" marker or neutral icon.
  - Trade buttons must be disabled.

## Output Contract
- Output format: **AI JSON v2**
- **AI Extension (Simple English):**
  - `reasoning`: Simple 1-sentence explanation (e.g., "Price broke the ceiling").
  - `action_hint`: Direct action (e.g., "Wait for pullback").
  - Only active via `/analyze/ai`.
- **Fast Signal:** Math-only scores (e.g. `Score: 64/100`).

## Safety Rules
- No overtrading
- No forced trades
- Risk is controlled
- Clean chart is more important than many signals

## Final Principle
This system does not predict the market.
It shows high-probability structures visually and lets the trader decide.

---

# Project Readme
*(Source: README.md)*

# Smart Money Compass AI (Backend Edition)

**Institutional-Grade Crypto Signal Engine**  
*Powered by Python, Redis, and OpenAI*

---

## Installation & Setup

### 1. Prerequisites
*   **Python 3.10+**: [Download Here](https://www.python.org/downloads/)
*   **Redis Server**: [Download for Windows](https://github.com/microsoftarchive/redis/releases)
    *   *Note: Ensure Redis is installed and the service is running on port 6379.*

### 2. Install Dependencies
Open a terminal in the project folder and run:
```bash
pip install -r requirements.txt
```

### 3. Configuration (.env)
Create a `.env` file in the root directory (or rename `.env.example`).
It must contain your OpenAI API key and Redis URL:
```ini
OPENAI_API_KEY=******-xxxx-xxxxxxxxxxxxxxxxxxxx
REDIS_URL=redis://localhost:6379
```

---


## Quick Start (Production)

To start the entire system (API + Data Ingestion) in one click:

1.  **Double-click** `start_production.bat`
2.  Wait for the windows to open:
    -   **Backend Window**: Will say "Application startup complete".
    -   **Ingestion Window**: Will say "Warming up analysis..."
3.  **Test API**: Open Chrome and visit `http://localhost:8000/signal/latest?symbol=BTCUSDT`

---

## Documentation

Detailed guides for developers are located in the `docs/` folder:

*   **[Frontend Integration Guide](docs/FRONTEND_INTEGRATION_GUIDE.md)**: How to connect your UI to this backend, including API endpoints and JSON formats.
*   **[System Architecture](docs/SMART_MONEY_COMPASS.md)**: Deep dive into the internal logic (Quality Gate, Pattern Engine).

---

## Dynamic Features (Hot Reload)

This system acts as a **Service**. You can control it remotely from the Frontend.

### 1. Add New Coin
Send a POST request to add a coin (e.g., SOLUSDT). The system will **automatically hot-reload** and start analyzing it in seconds.
```bash
POST /market/subscribe?symbol=SOLUSDT
```

### 2. Remove Coin
```bash
POST /market/unsubscribe?symbol=SOLUSDT
```

### 3. Active List (V2)
```bash
GET /market/active/v2
```

---

---

## Server Management

### Starting the System
1.  **Double-click** `start_production.bat`.
2.  Twowindows will appear:
    -   **Window 1 (API)**: "Application startup complete."
    -   **Window 2 (Ingestion)**: "Warming up analysis..." -> "Ingested".

### Stopping the System (Kill)
1.  Click the `X` button on both black terminal windows.
2.  Or press `Ctrl+C` in the terminal to stop the process.
3.  To ensure everything is dead, check Task Manager for `python.exe` or `redis-server.exe` if needed, but closing the windows usually works.

---

## Testing Guide (Postman & Chrome)

### 1. Test via Chrome (Simplest)
Just open your browser and paste this URL:
`http://localhost:8000/signal/latest?symbol=BTCUSDT&timeframe=5m`

*   **Change Symbol**: `?symbol=ETHUSDT` or `?symbol=SOLUSDT`
*   **Change Timeframe**: `?timeframe=1m` or `?timeframe=1h` or `?timeframe=1d`

### 2. Test via Postman (Advanced)

**Step A: Get Latest Signal (GET)**
*   **Method**: `GET` (Important! Select GET from the dropdown)
*   **URL**: `http://localhost:8000/signal/latest`
*   **Params**:
    *   `symbol`: `BTCUSDT`
    *   `timeframe`: `5m`
*   **Response**: Returns the full JSON signal.

**Step B: Add New Coin (POST)**
*   **Method**: `POST`
*   **URL**: `http://localhost:8000/market/subscribe`
*   **Params**: `symbol` = `DOGEUSDT`
*   **Result**: Check the Ingestion Window. It will say "RELOAD SIGNAL RECEIVED" and start tracking DOGE.

---


1.  **Ingestion Service (`scripts/binance_ws_test.py`)**:
    *   Connects to Binance WebSocket (Multi-Stream).
    *   Fetches 1m, 5m, 15m, 1h, 4h candles.
    *   Feeds data into the API.
    *   Listens to Redis for "Reload" commands.

2.  **API Layer (`app/api.py`)**:
    *   Receives market data.
    *   Triggers AI Analysis.
    *   Serves signals to Frontend via `GET /signal/latest`.

3.  **Core Brain (`app/engine`)**:
    *   Calculates technicals (RSI, MACD, Patterns).
    *   Applies "Iron Quality Gate" (Safety Filter).
    *   Generates AI Reasoning (OpenAI).

---

## Requirements

*   Python 3.10+
*   Redis Server (Running strictly on port 6379)
*   OpenAI API Key (Set in `.env`)

---

# Frontend Developer Cheat Sheet
*(Source: docs/FRONTEND_DEVELOPER_CHEAT_SHEET.md)*

# Frontend Developer Cheat Sheet
## Smart Money Compass API

This guide lists **everything** you need to build the UI.
**Base URL**: `http://localhost:8000`

---

## 1. Get Live Signal (Fast & Free)
**Use this for:** The main dashboard. Poll this every 3-5 seconds.
**Does it use AI?** NO. It is pure math (Brain).

- **URL**: `GET /signal/latest`
- **Params**:
  - `symbol` (e.g., `BTCUSDT`)
  - `timeframe` (e.g., `5m`, `15m`)

**Example Request:**
`GET http://localhost:8000/signal/latest?symbol=BTCUSDT&timeframe=5m`

**Example Response:**
```json
{
  "market": { "symbol": "BTCUSDT", "timeframe": "5m" },
  "patterns": [
    { "meta": { "name": "Ascending Channel" }, "geometry": { "lines": [...] } }
  ],
  "signals": [
    { "type": "BUY", "confidence": 0.85, "reasoning": "Brain only reasoning..." }
  ]
}
```

---

## 2. Analyze with AI (Slow & Paid)
**Use this for:** Only when the user clicks a specific "Ask AI" button.
**Does it use AI?** YES. It costs money per click.

- **URL**: `POST /analyze/ai`
- **Params**: `symbol`, `timeframe`

**Example Request:**
`POST http://localhost:8000/analyze/ai?symbol=BTCUSDT&timeframe=5m`

**Example Response:**
Same as above, but `reasoning` is a human-like paragraph.

---

## 3. Add a New Coin (Dynamic)
**Use this for:** A search bar where users can add a coin to the watch list.
**Effect**: Takes ~5 seconds to restart the backend feeder.

- **URL**: `POST /market/subscribe`
- **Params**: `symbol`

**Example Request:**
`POST http://localhost:8000/market/subscribe?symbol=DOGEUSDT`

**Response:**
```json
{ "status": "added", "symbol": "DOGEUSDT" }
```

---

## 4. Remove a Coin
**Use this for:** A "Delete" button on the watch list.
**Effect**: Stops tracking that coin.

- **URL**: `POST /market/unsubscribe`
- **Params**: `symbol`

**Example Request:**
`POST http://localhost:8000/market/unsubscribe?symbol=DOGEUSDT`

---

## 5. Get Active Coin List (V2 - CRUD Friendly)
**Use this for:** Showing the user what coins are currently correctly tracked.
**Does it use AI?** NO.

- **URL**: `GET /market/active/v2`

**Example Request:**
`GET http://localhost:8000/market/active/v2`

**Example Response:**
```json
[
  { "id": 1, "symbol": "BTCUSDT" },
  { "id": 2, "symbol": "ETHUSDT" },
  { "id": 3, "symbol": "SOLUSDT" },
  { "id": 4, "symbol": "DOGEUSDT" }
]
```

*(Legacy Note: `GET /market/active` still works and returns a simple string array for backward compatibility.)*

---

## 🎨 6. RENDERING GUIDE (V5 Patterns)

The API returns a `geometry` object for each pattern. Use this to draw on the chart.

### A. Drawing LINES (Channels, Trends)
Used for: `Double Top`, `Channel`, `Support/Resistance`.
- **Data**: `geometry.lines` (List of objects)
- **Draw**: A standard line connecting `from` point to `to` point.
- **Style**: Solid or Dashed (as specified).

```javascript
// Data Example
{
  "type": "resistance",
  "from": { "time": 1715000000, "price": 60000 },
  "to": { "time": 1715000300, "price": 60500 }
}
// Render: Draw Line(x1=time, y1=price, x2=time, y2=price)
```

### B. Drawing ICONS / MARKERS (Candlesticks)
Used for: `Doji`, `Hammer`, `Engulfing`.
- **Data**: `geometry.points` (List of objects)
- **Draw**: Place an Icon or Text label at specific coordinates.
- **Coordinates**: The `time` is the X-axis (Candle Time), `price` is Y-axis (height).

```javascript
// Data Example (Hammer)
{
  "points": [ { "time": 1715000000, "price": 59800 } ]
}
// Render: Draw "🔨" or "Hammer" label at X=1715000000, Y=59800
```

### C. Drawing ZONES (Smart Money - FVG/Blocks)
Used for: `Fair Value Gap`, `Order Block`, `Supply/Demand`.
- **Data**: `geometry.zones` (List of objects)
- **Draw**: A semi-transparent Rectangle (Box).
- **Coordinates**:
  - `from.time` = Left X
  - `from.price` = Top Y
  - `to.time` = Right X
  - `to.price` = Bottom Y

```javascript
// Data Example (Bullish FVG / Demand Zone)
{
  "type": "demand",
  "from": { "time": 1715000000, "price": 60200 }, // Top-Left
  "to": { "time": 1715000300, "price": 60100 }    // Bottom-Right
}
// Render: FillRect(x1, y1, x2, y2) with Color Green (Demand) or Red (Supply).
```
