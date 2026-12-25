"""Bounded Redis response cache for public GETs, scoped to one API process.

Each process has its own generation. Writes rotate it both before and after the
request, including failed requests, so in-flight reads cannot repopulate the
active generation with pre-write results. External ETL changes expire via TTL
or require restarting the web service. MongoDB remains authoritative.
"""
import hashlib
import logging
import os
import re
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4
from src.web.canonical_mapping import MAPPING_RUN

try:
    from redis.asyncio import Redis
    from redis.exceptions import RedisError
except ImportError:
    Redis = None
    RedisError = ConnectionError

LOG = logging.getLogger(__name__)
PATHS = re.compile(r'/api/(overview|companies|jobs|jobs-insights|auto-clusters(?:/[^/]+)?)\Z')


class ResponseCache:
    def __init__(self, app, url=None, ttl=None):
        self.app = app
        url = os.getenv('REDIS_URL', '') if url is None else url
        self.ttl = max(1, min(int(ttl or os.getenv('CACHE_TTL_SECONDS', '60')), 300))
        self.version = os.getenv('CACHE_DATA_VERSION', 'tinix-m1-606878-v1')
        self.generation = uuid4().hex
        if url and Redis is None:
            raise RuntimeError('Redis configured but client missing. Build with docker-compose.redis.yml.')
        self.client = Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3,
                                     max_connections=16) if url else None

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'lifespan':
            async def lifespan_send(message):
                if message['type'] in ('lifespan.shutdown.complete', 'lifespan.shutdown.failed') and self.client:
                    await self.client.aclose()
                await send(message)
            return await self.app(scope, receive, lifespan_send)
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        method = scope['method']
        if method not in ('GET', 'HEAD', 'OPTIONS'):
            self.generation = uuid4().hex
            try:
                return await self.app(scope, receive, send)
            finally:
                self.generation = uuid4().hex
        if method != 'GET' or not PATHS.fullmatch(scope['path']) or not self.client:
            return await self.app(scope, receive, send)
        # Personalized requests must never share this public-response cache.
        if any(k.lower() in (b'authorization', b'cookie') for k, _ in scope.get('headers', [])):
            return await self.app(scope, receive, send)
        pairs = parse_qsl(scope.get('query_string', b'').decode('utf-8'), keep_blank_values=True)
        query = urlencode(sorted(pairs, key=lambda pair: pair[0]))
        identity = f'{MAPPING_RUN}:{self.version}:{self.generation}:{scope["path"]}?{query}'
        key = 'tinix:http:' + hashlib.sha256(identity.encode()).hexdigest()
        state = b'MISS'
        try:
            cached = await self.client.get(key)
            if cached is not None:
                await send({'type': 'http.response.start', 'status': 200, 'headers': [
                    (b'content-type', b'application/json'), (b'content-length', str(len(cached)).encode()),
                    (b'x-tinix-cache', b'HIT')]})
                return await send({'type': 'http.response.body', 'body': cached})
        except RedisError:
            # No connection strings, credentials, payloads or exception strings in logs.
            LOG.warning('Redis unavailable/configuration error; reading authoritative API')
            state = b'ERROR'
        start = None
        chunks = []
        size = 0
        async def capture(message):
            nonlocal start, size
            if message['type'] == 'http.response.start':
                start = message
                message = {**message, 'headers': list(message.get('headers', [])) + [(b'x-tinix-cache', state)]}
            elif message['type'] == 'http.response.body':
                body = message.get('body', b'')
                size += len(body)
                if size <= 2 * 1024 * 1024:
                    chunks.append(body)
            await send(message)
        await self.app(scope, receive, capture)
        headers = dict(start.get('headers', [])) if start else {}
        if (state == b'MISS' and start and start['status'] == 200 and size <= 2 * 1024 * 1024
                and b'set-cookie' not in headers and b'application/json' in headers.get(b'content-type', b'')):
            try:
                await self.client.set(key, b''.join(chunks), ex=self.ttl)
            except RedisError:
                LOG.warning('Redis cache write failed; authoritative response already returned')
