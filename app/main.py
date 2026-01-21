"""
File: main.py
Purpose:
- Application Entry Point
- Initializes FastAPI, Database, and Background Workers

Responsibilities:
- Starts the web server
- Mounts API routers
- Manages application lifecycle (Startup/Shutdown)
- Initializes Backfill Manager

Interactions:
- Triggers app.modules.router.start_routing on startup
- Connects to Redis via app.modules.scaling
- Exposes endpoints defined in app.api
"""
from fastapi import FastAPI
from app.api import router as api_router
from app.utils.helpers import logger
from app.modules.scaling import redis_client
# from app.modules.router import router as market_router (DEPRECATED)
import asyncio

app = FastAPI(
    title="AI Trading Signal Engine (Production)",
    description="Professional-grade AI engine for generating trading signals based on OHLCV data. Powered by Redis and Background Workers.",
    version="2.0.0"
)

# --- CORS FIX (Network Error) ---
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Allow ALL frontends (React, Vue, localhost:3000, etc.)
    allow_credentials=True,
    allow_methods=["*"], # Allow GET, POST, OPTIONS, etc.
    allow_headers=["*"], # Allow all headers
)


app.include_router(api_router)

@app.on_event("startup")
async def startup_event():
    logger.info("AI Signal Engine starting up...")
    
    # 1. Backfill Removed (Handled by External Ingest Script)
    logger.info("Skipping internal backfill...")
    
    # 2. Router Logic Removed (Handled by external process)
    # The external "Eyes" service (binance_ws_test.py) manages ingestion.
    logger.info("Startup sequence complete. Waiting for external data ingestion...")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down...")
    await redis_client.close()
    logger.info("Redis connection closed.")

@app.get("/")
def root():
    return {"message": "AI Signal Engine (v2.0) is running. Docs at /docs"}
