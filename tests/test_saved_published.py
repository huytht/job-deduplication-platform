"""Saved feed contracts; no MongoDB or external services."""
from datetime import datetime, timezone, timedelta
import unittest

from bson import ObjectId

from tests import test_product_api as product_tests
from tests.test_product_api import FakeCollection


class SavedPublishedTests(unittest.TestCase):
    setUp = product_tests.ProductApiTests.setUp
    login = product_tests.ProductApiTests.login
    csrf_headers = product_tests.ProductApiTests.csrf_headers

    def setUp(self):
        product_tests.ProductApiTests.setUp(self)
        # MongoDB sorts mixed BSON types; the older fake assumes one Python type.
        collection = self.db.app_saved_jobs
        original_find = collection.find
        def find(*args, **kwargs):
            cursor = original_find(*args, **kwargs)
            def sort(spec):
                for key, direction in reversed(spec):
                    cursor.rows.sort(key=lambda row: (isinstance(row.get(key), str), row.get(key)),
                                     reverse=direction < 0)
                return cursor
            cursor.sort = sort
            return cursor
        collection.find = find

    def authenticate(self):
        self.db.job_submissions = FakeCollection()
        response = self.login()
        self.assertEqual(response.status_code, 200)
        return self.csrf_headers(response.json()['csrf_token'])

    def published(self, key='77', status='published'):
        row = {'_id': key, 'status': status, 'owner_id': 'private-owner',
               'timeline': [{'reason': 'private-review'}], 'analysis': {'secret': True},
               'published_at': datetime(2026, 12, 29, 9, tzinfo=timezone(timedelta(hours=7))),
               'content': {'job_title': 'Published analyst', 'company_name': 'Public Co',
                           'owner_id': 'nested-private', 'internal': 'hidden', 'id': 'spoofed'}}
        self.db.job_submissions.rows.append(row)
        return row

    def test_historical_numeric_collision_and_idempotent_prefixed_save(self):
        headers = self.authenticate()
        self.published()
        self.db.jobs_raw.rows.append({'_id': 77, 'id': 77, 'job_title': 'Historical analyst'})
        for key in ('77', 'published:77', 'published:77'):
            self.assertEqual(self.client.put('/api/saved-jobs/' + key, headers=headers).json(), {'saved': True})
        self.assertEqual({row['job_id'] for row in self.db.app_saved_jobs.rows}, {77, 'published:77'})
        payload = self.client.get('/api/saved-jobs').json()
        self.assertEqual(payload['total'], 2)
        by_source = {row['source']: row for row in payload['items']}
        self.assertEqual(by_source['historical']['id'], 77)
        public = by_source['published']
        self.assertEqual(public['id'], '77')
        self.assertEqual(public['job_id'], 'published:77')
        self.assertEqual(public['published_at'], '2026-12-29T02:00:00+00:00')
        self.assertTrue(public['available'])
        for field in ('owner_id', 'timeline', 'analysis', 'internal', 'content'):
            self.assertNotIn(field, public)

    def test_archived_after_save_is_hidden_and_owner_can_unsave(self):
        headers = self.authenticate()
        row = self.published()
        self.assertEqual(self.client.put('/api/saved-jobs/published:77', headers=headers).status_code, 200)
        row['status'] = 'archived'
        saved = self.client.get('/api/saved-jobs').json()
        self.assertEqual(saved, {'total': 1, 'items': [{'id': '77', 'job_id': 'published:77',
                         'source': 'published', 'available': False}]})
        self.assertEqual(self.client.put('/api/saved-jobs/published:77', headers=headers).status_code, 404)
        self.assertEqual(self.client.delete('/api/saved-jobs/published:77', headers=headers).json(), {'saved': False})
        self.assertEqual(self.db.app_saved_jobs.rows, [])

    def test_nonpublic_missing_and_invalid_references_cannot_be_saved(self):
        headers = self.authenticate()
        for status in ('draft', 'approved', 'archived', 'rejected'):
            self.published(status, status)
            self.assertEqual(self.client.put('/api/saved-jobs/published:' + status, headers=headers).status_code, 404)
        for key in ('published:missing', '88'):
            self.assertEqual(self.client.put('/api/saved-jobs/' + key, headers=headers).status_code, 404)
        for key in ('9223372036854775808', 'published:', 'published:a:b', 'unknown', 'published:' + 'a' * 81):
            self.assertEqual(self.client.put('/api/saved-jobs/' + key, headers=headers).status_code, 422)
        self.assertEqual(self.db.app_saved_jobs.rows, [])

    def test_authentication_csrf_and_other_user_ownership(self):
        self.db.job_submissions = FakeCollection()
        self.published()
        self.assertEqual(self.client.get('/api/saved-jobs').status_code, 401)
        self.assertEqual(self.client.put('/api/saved-jobs/published:77').status_code, 401)
        self.assertEqual(self.client.delete('/api/saved-jobs/published:77').status_code, 401)
        headers = self.authenticate()
        self.published()
        self.assertEqual(self.client.put('/api/saved-jobs/published:77').status_code, 403)
        self.assertEqual(self.client.delete('/api/saved-jobs/published:77').status_code, 403)
        self.client.put('/api/saved-jobs/published:77', headers=headers)
        self.db.app_saved_jobs.rows.append({'_id': ObjectId(), 'user_id': ObjectId(),
                                          'job_id': 'published:77', 'saved_at': datetime.now(timezone.utc)})
        self.assertEqual(self.client.get('/api/saved-jobs').json()['total'], 1)
        self.client.delete('/api/saved-jobs/published:77', headers=headers)
        self.assertEqual(len(self.db.app_saved_jobs.rows), 1)
        self.assertNotEqual(self.db.app_saved_jobs.rows[0]['user_id'], self.user_id)

    def test_missing_historical_and_deleted_published_keep_removable_refs(self):
        headers = self.authenticate()
        for i, key in enumerate((99, 'published:deleted')):
            self.db.app_saved_jobs.rows.append({'user_id': self.user_id, 'job_id': key,
                   'saved_at': datetime(2026, 12, 29, 1, i, tzinfo=timezone.utc)})
        payload = self.client.get('/api/saved-jobs').json()
        self.assertEqual(payload['total'], 2)
        self.assertTrue(all(not item['available'] for item in payload['items']))
        self.assertTrue(all(set(item) == {'id', 'job_id', 'source', 'available'} for item in payload['items']))
        for key in ('99', 'published:deleted'):
            self.assertEqual(self.client.delete('/api/saved-jobs/' + key, headers=headers).status_code, 200)
        self.assertEqual(self.db.app_saved_jobs.rows, [])

    def test_personal_overview_uses_same_public_references_and_ownership(self):
        headers = self.authenticate()
        from src.web.user_insights import create_user_insights_router
        self.client.app.include_router(create_user_insights_router(self.db, self.auth))
        self.published('visible')
        self.published('hidden', 'archived')
        self.db.jobs_raw.rows.append({'_id': 77, 'id': 77, 'job_title': 'Historical analyst'})
        for i, key in enumerate((77, 'published:visible', 'published:hidden')):
            self.db.app_saved_jobs.rows.append({'user_id': self.user_id, 'job_id': key,
                'saved_at': datetime(2026, 12, 29, 1, i, tzinfo=timezone.utc)})
        self.db.app_saved_jobs.rows.append({'user_id': ObjectId(), 'job_id': 'published:foreign',
                                           'saved_at': datetime.now(timezone.utc)})
        response = self.client.get('/api/me/overview')
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result['saved_total'], 3)
        self.assertEqual(result['kpis']['saved_total'], 3)
        items = {item['job_id']: item for item in result['recent_saved']}
        self.assertEqual(set(items), {77, 'published:visible', 'published:hidden'})
        self.assertTrue(items[77]['available'])
        self.assertEqual(items['published:visible']['id'], 'visible')
        self.assertEqual(items['published:visible']['source'], 'published')
        self.assertEqual(items['published:visible']['published_at'], '2026-12-29T02:00:00+00:00')
        self.assertNotIn('owner_id', items['published:visible'])
        self.assertEqual(set(items['published:hidden']), {'id', 'job_id', 'source', 'available', 'saved_at'})
        self.assertFalse(items['published:hidden']['available'])

    def test_naive_publication_time_is_utc_and_limit_applies_to_both_sources(self):
        headers = self.authenticate()
        row = self.published()
        row['published_at'] = datetime(2026, 12, 29, 1, 2, 3)
        self.client.put('/api/saved-jobs/published:77', headers=headers)
        self.assertEqual(self.client.get('/api/saved-jobs').json()['items'][0]['published_at'],
                         '2026-12-29T01:02:03+00:00')
        from unittest.mock import patch
        self.published('second')
        with patch('src.web.product_api.MAX_SAVED_JOBS', 1):
            self.assertEqual(self.client.put('/api/saved-jobs/published:77', headers=headers).status_code, 200)
            self.assertEqual(self.client.put('/api/saved-jobs/published:second', headers=headers).status_code, 409)


if __name__ == '__main__':
    unittest.main()
