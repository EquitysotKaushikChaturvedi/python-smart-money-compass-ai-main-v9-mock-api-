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
