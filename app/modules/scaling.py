"""
File: modules/scaling.py
Purpose: The "Database Driver" (Redis Connection)

What this file does:
1. It talks to the Redis Database.
2. It saves data (Set) and retrieves data (Get).
3. It handles the connection safely (Async).

Why it exists:
- So other files don't need to know *how* to talk to Redis.
- They just say "Save this," and this file handles the technical details.
"""

import redis.asyncio as redis
import json
from app.config import REDIS_URL

class RedisClient:
    def __init__(self):
        self.redis = redis.from_url(REDIS_URL, decode_responses=True)

    async def close(self):
        await self.redis.close()

    async def get(self, key):
        return await self.redis.get(key)

    async def set(self, key, value, ex=None):
        return await self.redis.set(key, value, ex=ex)

    async def publish(self, channel, message):
        return await self.redis.publish(channel, message)

    async def push_candle(self, key: str, candle_data: dict, limit: int = 500):
        """
        Push a new candle to the end of the list and trim to limit.
        Uses a Redis List: RPUSH + LTRIM
        """
        # Serialize candle if it's not a string
        val = json.dumps(candle_data)
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.rpush(key, val)
            pipe.ltrim(key, -limit, -1) # Keep last 'limit' items
            await pipe.execute()

    async def get_candles(self, key: str):
        """
        Get all candles from the list.
        """
        raw_list = await self.redis.lrange(key, 0, -1)
        return [json.loads(c) for c in raw_list]

    async def set_history(self, key: str, candles: list):
        """
        Overwrite the list with new history (Bulk Set).
        """
        # Serialize all
        vals = [json.dumps(c) for c in candles]
        if not vals: 
            return
            
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.delete(key)
            pipe.rpush(key, *vals)
            await pipe.execute()

    async def get_active_symbols(self):
        """Get set of active symbols."""
        members = await self.redis.smembers("active_symbols")
        return list(members) if members else []

    async def add_symbol(self, symbol: str):
        """Add symbol to active set."""
        await self.redis.sadd("active_symbols", symbol.upper())

    async def remove_symbol(self, symbol: str):
        """Remove symbol from active set."""
        await self.redis.srem("active_symbols", symbol.upper())

    async def publish_reload(self):
        """Notify ingestion service to reload config."""
        await self.redis.publish("ingest_control", "RELOAD")

    def get_sync_client(self):
        """
        Returns a SYNCHRONOUS client for the ingestion script 
        (since websocket-client is sync/threaded).
        """
        import redis
        return redis.from_url(REDIS_URL, decode_responses=True)

redis_client = RedisClient()
