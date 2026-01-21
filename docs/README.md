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
    *   **Window 1 (API)**: "Application startup complete."
    *   **Window 2 (Ingestion)**: "Warming up analysis..." -> "Ingested".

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
