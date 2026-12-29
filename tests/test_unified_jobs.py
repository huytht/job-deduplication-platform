"""Fixture regression tests for the public, published-first jobs feed."""
import sqlite3
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI

from src.search_terms import tokens
from src.web.auth import AuthService
from src.web.bm25 import ranked_search
from src.web.product_api import create_product_router
from test_product_api import ApiClient, FakeCollection, FakeCursor, FakeDatabase, matches, project


class Cursor(FakeCursor):
    def __init__(self, rows):
        super().__init__(rows)
        self.closed = False
        self.visited = 0
        self.bound = None

    def batch_size(self, _count):
        return self

    def limit(self, count):
        self.bound = count
        return super().limit(count)

    def close(self):
        self.closed = True

    def __iter__(self):
        for row in self.rows:
            self.visited += 1
            yield row


def nested_match(document, query):
    for key, value in query.items():
        if key == '$or':
            if not any(nested_match(document, clause) for clause in value):
                return False
        elif isinstance(value, dict) and '$lt' in value:
            actual = document.get(key)
            if isinstance(actual, datetime) and actual.tzinfo is None:
                actual = actual.replace(tzinfo=timezone.utc)
            if actual is None or actual >= value['$lt']:
                return False
        else:
            actual = document.get(key)
            if isinstance(actual, datetime) and actual.tzinfo is None:
                actual = actual.replace(tzinfo=timezone.utc)
            if not matches({key: actual}, {key: value}):
                return False
    return True


class Collection(FakeCollection):
    def find(self, query=None, projection=None):
        rows = []
        for row in self.rows:
            if not nested_match(row, query or {}):
                continue
            if projection and any(k.startswith('content.') for k in projection):
                public = {k: row[k] for k in ('_id', 'published_at') if k in row}
                public['content'] = {k.split('.', 1)[1]: row.get('content', {}).get(k.split('.', 1)[1])
                                     for k in projection if k.startswith('content.')}
                rows.append(public)
            else:
                rows.append(project(row, projection))
        self.last_cursor = Cursor(rows)
        return self.last_cursor


class Index:
    def __init__(self, rows):
        self.rows = rows
        self.run = 'fixture'
        self.available = True
        self.mapping = SimpleNamespace(manifest=lambda: {'run_id': 'mapping'},
                                       flags=lambda ids: {i: (i, i % 2 == 0) for i in ids})

    def manifest(self):
        return {'run_id': self.run, 'schema_version': 2} if self.available else None

    def search(self, **kwargs):
        if not self.available:
            raise FileNotFoundError()
        ids = [r['id'] for r in self.rows if r['id'] > kwargs.get('after', 0)
               and (not kwargs.get('representative_only') or r['id'] % 2 == 0)]
        return ids[:kwargs['limit']], self.manifest()

    def ranked(self, q, **kwargs):
        if not self.available:
            raise FileNotFoundError()
        conn = sqlite3.connect(':memory:')
        try:
            conn.executescript('CREATE TABLE jobs(job_id INTEGER PRIMARY KEY,title_length INT,company_key TEXT,location_key TEXT,industry TEXT,year INT); CREATE TABLE postings(term TEXT,job_id INT,tf INT); CREATE TABLE term_stats(term TEXT,df INT,total_tf INT);')
            for row in self.rows:
                words = tokens(row['job_title'])
                conn.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)', (row['id'], len(words), 'acme', 'hà nội', 'IT', 2026))
                conn.executemany('INSERT INTO postings VALUES(?,?,?)', [(word, row['id'], count) for word, count in Counter(words).items()])
            conn.execute('INSERT INTO term_stats SELECT term,count(*),sum(tf) FROM postings GROUP BY term')
            meta = {**self.manifest(), 'rows': len(self.rows), 'title_average_length': sum(len(tokens(r['job_title'])) for r in self.rows) / len(self.rows)}
            ranked, scope = ranked_search(conn, meta, q, **kwargs)
            return ranked, meta, scope
        finally:
            conn.close()


class UnifiedJobsTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDatabase()
        self.db.jobs_raw = Collection([{'_id': i, 'id': i, 'job_title': 'Python Python engineer' if i % 2 == 0 else 'Python engineer',
                                      'company_name': 'Acme', 'year': 2026} for i in range(1, 9)])
        self.instant = datetime(2026, 12, 29, 10, tzinfo=timezone.utc)
        self.db.job_submissions = Collection([
            self.submission('a', 0), self.submission('b', 0), self.submission('c', -1),
            self.submission('private', 2, status='draft'),
        ])
        self.index = Index(self.db.jobs_raw.rows)
        app = FastAPI()
        with patch('src.web.product_api.SearchIndex', return_value=self.index):
            app.include_router(create_product_router(self.db, AuthService(self.db), root=Path('/tmp/unified-fixture')))
        self.client = ApiClient(app)

    def submission(self, key, days, status='published', **content):
        return {'_id': key, 'status': status, 'published_at': self.instant + timedelta(days=days),
                'owner_id': 'secret-owner', 'review_notes': 'secret',
                'content': {'job_title': 'Python engineer', 'company_name': 'Acme', 'year': 2026,
                            'job_industry': ' IT phần mềm ', 'location': 'Hà Nội',
                            'salary': '10.000.000 VND/tháng', 'experience_level': '2 năm',
                            'owner_id': 'nested-secret', **content}}

    def get(self, **params):
        response = self.client.get('/api/jobs', params={'source': 'all', 'limit': 2, **params})
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()

    def test_default_historical_contract_and_annotation(self):
        body = self.client.get('/api/jobs', params={'limit': 2}).json()
        self.assertEqual([r['id'] for r in body['items']], [1, 2])
        self.assertTrue(all(r['source'] == 'historical' for r in body['items']))
        self.assertNotIn('_item_cursors', body)

    def test_paginate_across_boundary_without_repeats(self):
        seen = []
        params = {}
        while True:
            page = self.get(**params)
            seen.extend(r['id'] for r in page['items'])
            if not page['next_cursor']:
                break
            params['after'] = page['next_cursor']
        self.assertEqual(seen, ['a', 'b', 'c', *range(1, 9)])
        self.assertLessEqual(self.db.jobs_raw.last_cursor.bound, 4)
        self.assertTrue(self.db.job_submissions.last_cursor.closed)

    def test_peek_exact_across_boundary_and_direct_jump(self):
        body = self.get(peek_pages=3)
        self.assertEqual(body['window_count'], 8)
        self.assertTrue(body['has_more_after_peek'])
        self.assertEqual(len(body['page_cursors']), 3)
        self.assertEqual(body['next_cursor'], body['page_cursors'][0])
        for cursor, expected in zip(body['page_cursors'], [['c', 1], [2, 3], [4, 5]]):
            self.assertEqual([r['id'] for r in self.get(after=cursor)['items']], expected)
        tail = self.get(after=body['page_cursors'][-1], peek_pages=3)
        self.assertEqual(tail['window_count'], 5)
        self.assertFalse(tail['has_more_after_peek'])
        self.assertEqual(len(tail['page_cursors']), 2)

    def test_empty_and_exact_full_published_window(self):
        body = self.get(source='published', limit=3, peek_pages=2)
        self.assertIsNone(body['next_cursor'])
        self.assertEqual(body['window_count'], 3)
        self.assertFalse(body['has_more_after_peek'])
        self.assertEqual(body['page_cursors'], [])
        empty = self.get(source='published', q='missing', peek_pages=3)
        self.assertEqual(empty['window_count'], 0)
        self.assertEqual(empty['items'], [])

    def test_only_public_allowlist_and_utc_naive_datetime(self):
        self.db.job_submissions.rows[0]['published_at'] = self.instant.replace(tzinfo=None)
        # Fake sorting expects homogeneous timestamps; normalize the rest to mirror Mongo dates.
        for row in self.db.job_submissions.rows:
            row['published_at'] = row['published_at'].replace(tzinfo=None)
        body = self.get(source='published')
        first = body['items'][0]
        self.assertEqual(first['id'], 'a')
        self.assertEqual(first['published_at'], '2026-12-29T10:00:00+00:00')
        self.assertEqual(set(first), {'id', 'source', 'published_at', 'job_title', 'company_name', 'year', 'job_industry', 'location', 'experience_level', 'salary'})
        self.assertNotIn('secret', str(body))

    def test_filters_apply_before_page_and_industry_grouping(self):
        self.db.job_submissions.rows[0]['content']['company_name'] = 'Other'
        body = self.get(source='published', company='acme', industry='it PHẦN mềm', location='hà nội',
                        year=2026, salary_band='10_20', experience_band='1_3')
        self.assertEqual([r['id'] for r in body['items']], ['b', 'c'])
        self.assertEqual(self.get(source='published', education='Đại học')['items'], [])
        self.assertEqual(self.get(source='published', q='.*')['items'], [])
        self.assertEqual(self.get(source='published', q='!!!', search_mode='title_terms')['items'], [])
        self.assertEqual(self.get(source='published', q='!!!', search_mode='bm25')['items'], [])
        self.assertEqual(self.get(source='published', q='Acme')['items'][0]['id'], 'b')
        self.db.job_submissions.rows[1]['content']['job_description'] = 'Unique text'
        self.assertEqual([r['id'] for r in self.get(source='published', q='Unique')['items']], ['b'])
        self.assertEqual(self.get(source='published', year=2025)['items'], [])

    def test_cursor_scoped_to_source_limit_filters_mapping_index(self):
        cursor = self.get()['next_cursor']
        for change in [{'source': 'published'}, {'limit': 3}, {'company': 'Acme'}, {'search_mode': 'title_terms'}]:
            response = self.client.get('/api/jobs', params={'source': 'all', 'limit': 2, 'after': cursor, **change})
            self.assertEqual(response.status_code, 400, change)
        self.index.run = 'new-index'
        self.assertEqual(self.client.get('/api/jobs', params={'source': 'all', 'limit': 2, 'after': cursor}).status_code, 400)
        for change in [{'after': ''}, {'after': 'bad'}, {'source': 'wrong'}, {'mapping_run_id': 'old'}]:
            response = self.client.get('/api/jobs', params={'source': 'all', **change})
            self.assertIn(response.status_code, [400, 422])

    def test_representative_filter_only_historical(self):
        body = self.get(representative_only='true', peek_pages=4)
        self.assertEqual(body['window_count'], 7)
        cursor = None
        seen = []
        while True:
            page = self.get(representative_only='true', **({'after': cursor} if cursor else {}))
            seen.extend(r['id'] for r in page['items'])
            cursor = page['next_cursor']
            if not cursor:
                break
        self.assertEqual(seen, ['a', 'b', 'c', 2, 4, 6, 8])

    def test_all_requires_mapping_even_if_published_fills_window(self):
        self.index.mapping.manifest = lambda: None
        response = self.client.get('/api/jobs', params={'source': 'all', 'limit': 1, 'representative_only': 'true'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(len(self.get(source='published', representative_only='true')['items']), 2)

    def test_published_without_index_and_stream_stops_at_window(self):
        self.index.available = False
        self.db.job_submissions.rows = [self.submission(f'{i:04}', -i) for i in range(300)]
        body = self.get(source='published')
        self.assertEqual(len(body['items']), 2)
        self.assertEqual(self.db.job_submissions.last_cursor.visited, 3)
        self.assertEqual(self.get(source='published', search_mode='bm25', q='Python')['items'][0]['id'], '0000')
        self.assertEqual(self.client.get('/api/jobs', params={'source': 'all', 'search_mode': 'title_terms', 'q': 'missing'}).status_code, 503)

    def test_bm25_keeps_real_historical_ranking_without_published_score(self):
        seen, cursor = [], None
        while True:
            page = self.get(search_mode='bm25', q='python engineer', **({'after': cursor} if cursor else {}))
            seen.extend(page['items'])
            cursor = page['next_cursor']
            if cursor:
                self.assertLessEqual(len(cursor), 240)
            if not cursor:
                break
        self.assertEqual([r['id'] for r in seen[:3]], ['a', 'b', 'c'])
        self.assertTrue(all('bm25_score' not in r for r in seen[:3]))
        reference = self.client.get('/api/jobs', params={'search_mode': 'bm25', 'q': 'python engineer'}).json()['items']
        self.assertEqual(seen[3:], reference)
        self.db.job_submissions.rows[0]['content']['job_title'] = 'Python only'
        self.assertEqual([r['id'] for r in self.get(source='published', search_mode='bm25', q='python engineer')['items']], ['b', 'c'])
        self.assertEqual(self.client.get('/api/jobs', params={'source': 'published', 'search_mode': 'bm25', 'q': 'a b c d e f g h i'}).status_code, 422)


if __name__ == '__main__':
    unittest.main()
