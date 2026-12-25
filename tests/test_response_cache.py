"""Run with a dedicated/local Redis; test data is TTL-bounded, no MongoDB writes."""
import asyncio
import os
import unittest

from src.web.response_cache import ResponseCache


async def call(app, path='/api/overview', query=b'', method='GET', headers=None):
    messages = []
    async def receive():
        return {'type': 'http.request', 'body': b'', 'more_body': False}
    async def send(message):
        messages.append(message)
    await app({'type': 'http', 'method': method, 'path': path,
               'query_string': query, 'headers': headers or []}, receive, send)
    start = next(m for m in messages if m['type'] == 'http.response.start')
    return start, b''.join(m.get('body', b'') for m in messages)


class CacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.count = 0
        self.status = 200
        async def origin(scope, receive, send):
            self.count += 1
            await send({'type': 'http.response.start', 'status': self.status,
                        'headers': [(b'content-type', b'application/json')]})
            await send({'type': 'http.response.body', 'body': b'{"value":1}'})
        self.origin = origin
        self.cache = ResponseCache(origin, url=os.environ['REDIS_URL'], ttl=1)

    async def asyncTearDown(self):
        await self.cache.client.aclose()

    async def test_hit_expiry_filter_isolation(self):
        a, body = await call(self.cache)
        b, again = await call(self.cache)
        self.assertEqual(dict(a['headers'])[b'x-tinix-cache'], b'MISS')
        self.assertEqual(dict(b['headers'])[b'x-tinix-cache'], b'HIT')
        self.assertEqual(body, again)
        self.assertEqual(self.count, 1)
        await call(self.cache, query=b'q=another')
        self.assertEqual(self.count, 2)
        await asyncio.sleep(1.1)
        await call(self.cache)
        self.assertEqual(self.count, 3)

    async def test_query_order_and_duplicates(self):
        await call(self.cache, query=b'q=a&limit=5')
        start, _ = await call(self.cache, query=b'limit=5&q=a')
        self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'HIT')
        await call(self.cache, query=b'q=a&q=b')
        await call(self.cache, query=b'q=b&q=a')
        self.assertEqual(self.count, 3)

    async def test_search_filter_and_mapping_scope(self):
        from unittest.mock import patch
        await call(self.cache,path='/api/jobs',query=b'representative_only=false')
        await call(self.cache,path='/api/jobs',query=b'representative_only=true')
        self.assertEqual(self.count,2)
        with patch('src.web.response_cache.MAPPING_RUN','another-mapping'):
            await call(self.cache,path='/api/jobs',query=b'representative_only=true')
        self.assertEqual(self.count,3)
        await call(self.cache,path='/api/jobs',query=b'representative_only=true')
        self.assertEqual(self.count,3)

    async def test_write_invalidation(self):
        await call(self.cache)
        await call(self.cache, path='/api/pairs/probe/decision', method='PUT')
        start, _ = await call(self.cache)
        self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'MISS')
        self.assertEqual(self.count, 3)

    async def test_no_cache_errors_or_personalized_or_other_routes(self):
        self.status = 404
        await call(self.cache); await call(self.cache)
        self.status = 200
        for _ in range(2):
            await call(self.cache, headers=[(b'authorization', b'test')])
            await call(self.cache, path='/api/pairs')
        self.assertEqual(self.count, 6)

    async def test_outage_falls_back(self):
        cache = ResponseCache(self.origin, url='redis://127.0.0.1:1/0')
        try:
            start, body = await call(cache)
            self.assertEqual(start['status'], 200)
            self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'ERROR')
            self.assertEqual(body, b'{"value":1}')
        finally:
            await cache.client.aclose()

    async def test_inflight_read_cannot_repopulate_active_generation(self):
        started, release = asyncio.Event(), asyncio.Event()
        async def slow_origin(scope, receive, send):
            self.count += 1
            if scope['method'] == 'GET' and self.count == 1:
                started.set()
                await release.wait()
            await send({'type': 'http.response.start', 'status': 200,
                        'headers': [(b'content-type', b'application/json')]})
            await send({'type': 'http.response.body', 'body': b'{"ok":true}'})
        cache = ResponseCache(slow_origin, url=os.environ['REDIS_URL'])
        try:
            pending = asyncio.create_task(call(cache))
            await started.wait()
            await call(cache, method='PUT')
            release.set()
            await pending
            start, _ = await call(cache)
            self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'MISS')
            self.assertEqual(self.count, 3)
        finally:
            await cache.client.aclose()


if __name__ == '__main__':
    unittest.main(verbosity=2)
