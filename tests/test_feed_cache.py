"""Isolated middleware contracts: fixture feed, real submission writes, fake Redis.

No live Redis/MongoDB access. This verifies one-process generation invalidation;
independent workers do not share generations, and external writes rely on TTL.
"""
import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, Request
from src.web.response_cache import ResponseCache, RedisError
from src.web.submissions import create_submission_router
from test_product_api import ApiClient, FakeCollection
from test_response_cache import call


class FakeRedis:
    def __init__(self):
        self.now = 0
        self.values = {}
        self.gets = 0
        self.sets = 0
        self.unavailable = False

    async def get(self, key):
        self.gets += 1
        if self.unavailable:
            raise RedisError('fixture outage')
        value, expiry = self.values.get(key, (None, 0))
        return value if self.now < expiry else None

    async def set(self, key, value, ex):
        self.sets += 1
        self.values[key] = (value, self.now + ex)


class SubmissionCollection(FakeCollection):
    def update_one(self, query, update, upsert=False):
        result = super().update_one(query, update, upsert)
        if result.matched_count:
            row = next(r for r in self.rows if r['_id'] == query['_id'])
            for key, amount in update.get('$inc', {}).items():
                row[key] = row.get(key, 0) + amount
            for key, value in update.get('$push', {}).items():
                row.setdefault(key, []).append(value)
        return result


class PublisherAuth:
    def require_authenticated(self):
        return {'_id': 'publisher', 'username': 'fixture.publisher', 'role': 'publisher'}

    def require_roles(self, *roles):
        return self.require_authenticated

    def require_write(self, request, user):
        pass


class FeedCacheTests(unittest.TestCase):
    def setUp(self):
        self.redis = FakeRedis()
        self.origin_reads = 0
        self.db = SimpleNamespace(job_submissions=SubmissionCollection([
            {'_id': 'submission-1', 'owner_id': 'author', 'version': 1,
             'status': 'approved', 'content': {'job_title': 'Published fixture'}}
        ]))
        app = FastAPI()
        app.include_router(create_submission_router(self.db, PublisherAuth()))

        @app.get('/api/jobs')
        def feed(request: Request, source: str = 'historical'):
            # Fixture isolates middleware identity from feed-query implementation.
            self.origin_reads += 1
            items = [] if source == 'published' else ['historical-1']
            if source in ('all', 'published'):
                items += [r['_id'] for r in self.db.job_submissions.rows if r['status'] == 'published']
            return {'items': items, 'source': source,
                    'query': list(request.query_params.multi_items()),
                    'viewer': request.headers.get('authorization') or request.headers.get('cookie')}

        self.cache = ResponseCache(app, url='', ttl=10)
        self.cache.client = self.redis
        self.client = ApiClient(self.cache)

    def get(self, query='', expected='MISS', headers=None):
        response = self.client.get('/api/jobs' + ('?' + query if query else ''), headers=headers)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.headers.get('x-tinix-cache'), expected)
        return response.json()

    def test_sources_have_distinct_cached_payloads(self):
        self.db.job_submissions.rows[0]['status'] = 'published'
        for source, expected in [('all', ['historical-1', 'submission-1']),
                                 ('published', ['submission-1']), ('historical', ['historical-1'])]:
            with self.subTest(source=source):
                query = 'source=' + source
                self.assertEqual(self.get(query)['items'], expected)
                self.assertEqual(self.get(query, 'HIT')['items'], expected)
        self.assertEqual(self.origin_reads, 3)

    def test_filter_representative_cursor_and_mapping_query_isolation(self):
        queries = ['source=all', 'source=all&q=engineer', 'source=all&company=Acme',
                   'source=all&location=Hanoi', 'source=all&representative_only=true',
                   'source=all&after=opaque-page-2', 'source=all&mapping_run_id=one',
                   'source=all&mapping_run_id=two', 'source=all&limit=1']
        for query in queries:
            first = self.get(query)
            self.assertEqual(self.get(query, 'HIT'), first)
        self.assertEqual(self.origin_reads, len(queries))

    def test_mapping_generation_and_duplicate_order(self):
        first = self.get('source=all&q=a&q=b')
        self.get('source=all&q=b&q=a')
        with patch('src.web.response_cache.MAPPING_RUN', 'fixture-new-snapshot'):
            self.get('source=all&q=a&q=b')
            self.get('source=all&q=a&q=b', 'HIT')
        self.assertEqual(self.get('source=all&q=a&q=b', 'HIT'), first)
        self.assertEqual(self.origin_reads, 3)

    def test_publish_and_archive_invalidate_public_feed(self):
        for source in ('all', 'published', 'historical'):
            self.get('source=' + source)
            self.get('source=' + source, 'HIT')
        for action, version, visible in [('publish', 1, True), ('archive', 2, False)]:
            before = self.cache.generation
            result = self.client.post('/api/submissions/submission-1/actions', json={
                'action': action, 'expected_version': version, 'reason': 'Fixture transition'})
            self.assertEqual(result.status_code, 200, result.content)
            self.assertNotEqual(self.cache.generation, before)
            for source in ('all', 'published', 'historical'):
                query = 'source=' + source
                payload = self.get(query)
                self.assertEqual('submission-1' in payload['items'], visible and source != 'historical')
                self.assertEqual(self.get(query, 'HIT'), payload)

    def test_failed_write_also_rotates_generation(self):
        self.get('source=all')
        response = self.client.post('/api/submissions/submission-1/actions', json={
            'action': 'archive', 'expected_version': 1, 'reason': 'Invalid transition'})
        self.assertEqual(response.status_code, 409)
        self.get('source=all')

    def test_authorization_and_cookie_never_read_or_fill_public_cache(self):
        public = self.get('source=all')
        counts = self.redis.gets, self.redis.sets
        for name in ('Authorization', 'Cookie'):
            for identity in ('viewer-one', 'viewer-two'):
                private = self.get('source=all', None, {name: identity})
                self.assertEqual(private['viewer'], identity)
        self.assertEqual((self.redis.gets, self.redis.sets), counts)
        self.assertEqual(self.get('source=all', 'HIT'), public)

    def test_external_change_is_bounded_by_ttl(self):
        before = self.get('source=published')
        self.db.job_submissions.rows[0]['status'] = 'published'
        self.assertEqual(self.get('source=published', 'HIT'), before)
        self.redis.now += 10
        self.assertEqual(self.get('source=published')['items'], ['submission-1'])

    def test_redis_outage_returns_authoritative_content(self):
        self.get('source=published')
        self.db.job_submissions.rows[0]['status'] = 'published'
        self.redis.unavailable = True
        self.assertEqual(self.get('source=published', 'ERROR')['items'], ['submission-1'])


class InflightFeedCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_before_and_during_write_cannot_seed_final_generation(self):
        read_started, write_started = asyncio.Event(), asyncio.Event()
        release_read, release_write = asyncio.Event(), asyncio.Event()
        state = {'published': False, 'reads': 0}

        async def origin(scope, receive, send):
            snapshot = state['published']
            if scope['method'] == 'POST':
                write_started.set()
                await release_write.wait()
                state['published'] = True
            else:
                state['reads'] += 1
                if state['reads'] == 1:
                    read_started.set()
                    await release_read.wait()
            await send({'type': 'http.response.start', 'status': 200,
                        'headers': [(b'content-type', b'application/json')]})
            await send({'type': 'http.response.body', 'body': json.dumps({'published': snapshot}).encode()})

        cache = ResponseCache(origin, url='')
        cache.client = FakeRedis()
        pending_read = asyncio.create_task(call(cache, path='/api/jobs', query=b'source=all'))
        await asyncio.wait_for(read_started.wait(), 2)
        pending_write = asyncio.create_task(call(cache, path='/api/submissions/fixture/actions', method='POST'))
        await asyncio.wait_for(write_started.wait(), 2)
        await call(cache, path='/api/jobs', query=b'source=all')  # during write
        release_write.set()
        await pending_write
        release_read.set()
        await pending_read  # old read finishes after the write
        start, body = await call(cache, path='/api/jobs', query=b'source=all')
        self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'MISS')
        self.assertTrue(json.loads(body)['published'])
        start, again = await call(cache, path='/api/jobs', query=b'source=all')
        self.assertEqual(dict(start['headers'])[b'x-tinix-cache'], b'HIT')
        self.assertEqual(body, again)


if __name__ == '__main__':
    unittest.main(verbosity=2)
