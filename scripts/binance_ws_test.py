"""
AI Trading Signal Engine - Live Data Connector (Binance Multi-Coin)
-------------------------------------------------------------------
This script connects to the Binance WebSocket API using COMBINED STREAMS.
It monitors MULTIPLE coins simultaneously AND MULTIPLE TIMEFRAMES.

Features:
- Dynamic Config: Fetches active symbols from Redis.
- Hot Reload: Listens to 'ingest_control' channel for updates.
- Auto-Ingest: Feeds data to Backend API.

Supported Timeframes: 1m, 5m, 15m, 1h, 4h
"""
import json
import requests
import websocket
import datetime
import sys
import time
import threading
import redis

# ===================================================================
# CONFIGURATION
# ===================================================================
DEFAULT_SYMBOLS = ["btcusdt", "ethusdt", "solusdt", "xrpusdt", "bnbusdt"]
TIMEFRAMES = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "1w", "1M"] 
LIMIT = 300 # Startup history (Coverage for 200 SMA)

# API endpoints
API_URL_HISTORY = "http://127.0.0.1:8000/feed/history"
API_URL_CANDLE = "http://127.0.0.1:8000/feed/candle"
BINANCE_REST_URL = "https://api.binance.com/api/v3/klines"
REDIS_URL = "redis://localhost:6379"

# Global State
ws_app = None
should_reload = False
active_symbols = []
buffers = {}

# ===================================================================

def get_redis_sync():
    return redis.from_url(REDIS_URL, decode_responses=True)

def parse_rest_candle(c):
    return {
        "timestamp": datetime.datetime.fromtimestamp(c[0] / 1000, tz=datetime.timezone.utc).isoformat(),
        "open": float(c[1]),
        "high": float(c[2]),
        "low": float(c[3]),
        "close": float(c[4]),
        "volume": float(c[5])
    }

def fetch_history(symbol_upper, timeframe):
    print(f"   Fetching history for {symbol_upper} [{timeframe}]...")
    params = {"symbol": symbol_upper, "interval": timeframe, "limit": LIMIT}
    try:
        resp = requests.get(BINANCE_REST_URL, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return [parse_rest_candle(c) for c in data]
    except Exception as e:
        print(f"   Error fetching {symbol_upper} {timeframe}: {e}")
        return []

def send_history_to_api(symbol_upper, timeframe, candles):
    payload = { "symbol": symbol_upper, "timeframe": timeframe, "candles": candles, "user_context": None }
    try:
        requests.post(API_URL_HISTORY, json=payload, timeout=5)
    except Exception as e:
        print(f"   -> Failed to sync history: {e}")

def send_candle_to_api(symbol_upper, timeframe, candle):
    payload = { "symbol": symbol_upper, "timeframe": timeframe, "candles": [candle], "user_context": None }
    try:
        resp = requests.post(API_URL_CANDLE, json=payload, timeout=2)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        print(f"[{symbol_upper}] API Feed Failed: {e}")
        return None

def process_ai_result(symbol_upper, timeframe, res, candle_data=None):
    if not res: return
    sig = res.get('signal', {})
    status = sig.get('reasoning', '')
    now_str = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{now_str}] {symbol_upper} {timeframe} -> Ingested ({status})")

def on_message(ws, message):
    global buffers
    try:
        msg_json = json.loads(message)
        data = msg_json.get('data', {})
        if not data: return

        k = data.get('k')
        if not k: return

        symbol_upper = k['s']
        timeframe = k['i']
        is_closed = k['x']

        if is_closed:
            new_candle = {
                "timestamp": datetime.datetime.fromtimestamp(k['t'] / 1000, tz=datetime.timezone.utc).isoformat(),
                "open": float(k['o']), "high": float(k['h']), "low": float(k['l']), "close": float(k['c']), "volume": float(k['v'])
            }

            # Update Buffer
            if symbol_upper not in buffers: buffers[symbol_upper] = {}
            if timeframe not in buffers[symbol_upper]: buffers[symbol_upper][timeframe] = []
            
            buf = buffers[symbol_upper][timeframe]
            if len(buf) >= LIMIT: buf.pop(0)
            buf.append(new_candle)

            # Send to AI
            res = send_candle_to_api(symbol_upper, timeframe, new_candle)
            process_ai_result(symbol_upper, timeframe, res, new_candle)

    except Exception as e:
        print(f"WebSocket Message Error: {e}")

def on_error(ws, error):
    print(f"WebSocket Error: {error}")

def on_close(ws, close_status_code, close_msg):
    print("WebSocket Closed.")

def on_open(ws):
    print(f"Connected to Binance Stream")
    print(f"Monitoring: {', '.join(active_symbols)}")

def fetch_active_symbols():
    try:
        r = get_redis_sync()
        members = r.smembers("active_symbols")
        if members:
            return list(members)
        else:
            # Init defaults
            print("Redis active_symbols empty. Seeding defaults...")
            for s in DEFAULT_SYMBOLS:
                 r.sadd("active_symbols", s.upper())
            return [s.upper() for s in DEFAULT_SYMBOLS]
    except Exception as e:
        print(f"Redis Connection Error: {e}")
        return [s.upper() for s in DEFAULT_SYMBOLS]

def listen_for_reload():
    global should_reload, ws_app
    r = get_redis_sync()
    pubsub = r.pubsub()
    pubsub.subscribe("ingest_control")
    print("Listening for Hot Reload events...")
    
    for message in pubsub.listen():
        if message['type'] == 'message' and message['data'] == 'RELOAD':
            print("\n!!!! RELOAD SIGNAL RECEIVED !!!!")
            should_reload = True
            if ws_app:
                ws_app.close() # Force close to trigger recreation loop

def wait_for_api():
    """Polls the API health endpoint until it comes online."""
    print("Waiting for Backend API to come online...", end="", flush=True)
    url = "http://127.0.0.1:8000/health"
    while True:
        try:
            r = requests.get(url, timeout=1)
            if r.status_code == 200:
                print(" [CONNECTED]")
                return
        except:
            pass
        print(".", end="", flush=True)
        time.sleep(1)

def run_service():
    global ws_app, active_symbols, buffers, should_reload
    
    # Block until API is ready
    wait_for_api()
    
    # Start Control Listener
    t = threading.Thread(target=listen_for_reload, daemon=True)
    t.start()
    
    while True:
        should_reload = False
        
        # 1. Config
        active_symbols = fetch_active_symbols()
        print(f"Active Config: {active_symbols}")
        
        # 2. Pre-load History
        buffers = {s.upper(): {tf: [] for tf in TIMEFRAMES} for s in active_symbols}
        print("Pre-loading history...")
        for s in active_symbols:
            for tf in TIMEFRAMES:
                hist = fetch_history(s, tf)
                if hist:
                    buffers[s][tf] = hist
                    send_history_to_api(s, tf, hist)
                    
                    # WARMUP: Trigger immediate analysis on the last closed candle
                    # This ensures the API has a "Latest Signal" immediately, 
                    # instead of waiting minutes for the next live close.
                    if len(hist) > 0:
                        last_c = hist[-1]
                        print(f"   -> Warming up analysis for {s} {tf}...")
                        send_candle_to_api(s, tf, last_c)

                time.sleep(0.1)

        # 3. Build URL
        streams = []
        for s in active_symbols:
            for tf in TIMEFRAMES:
                streams.append(f"{s.lower()}@kline_{tf}")
        
        stream_string = "/".join(streams)
        url = f"wss://stream.binance.com:9443/stream?streams={stream_string}"
        
        # 4. Connect
        print(f"Connecting to Binance...")
        ws_app = websocket.WebSocketApp(
            url,
            on_open=on_open,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close
        )
        
        ws_app.run_forever()
        
        if should_reload:
            print("Reloading configuration in 2s...")
            time.sleep(2)
            continue # Loop back to start
        else:
            print("Unexpected Close. Reconnecting in 5s...")
            time.sleep(5)

if __name__ == "__main__":
    run_service()
