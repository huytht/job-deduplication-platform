"""Read-only ASGI fixtures: BSON datetime -> submission JSON UTC contract."""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import unittest

from bson import BSON, CodecOptions
from fastapi import FastAPI
from src.web.submissions import create_submission_router, output
from test_product_api import ApiClient, FakeCollection, FakeCursor


class SubmissionTimestampTests(unittest.TestCase):
    def setUp(self):
        # PyMongo default codec returns a naive datetime for BSON UTC timestamps.
        naive = BSON.encode({'at': datetime(2026, 12, 29, 5, 3, tzinfo=timezone.utc)}).decode()['at']
        aware = BSON.encode({'at': datetime(2026, 12, 29, 5, 3, tzinfo=timezone.utc)}).decode(codec_options=CodecOptions(tz_aware=True))['at']
        self.row = {'_id': 'fixture', 'owner_id': 'owner', 'status': 'published',
                    'content': {'job_title': 'Fixture', 'day': '2026-12-29'},
                    'created_at': naive, 'updated_at': aware,
                    'published_at': datetime(2026, 12, 30, 0, 3, tzinfo=timezone(timedelta(hours=7))),
                    'analysis': {'checked_at': naive}, 'timeline': [{'at': aware}],
                    'empty': None, 'invalid': 'not-a-date', 'date_only': date(2026, 12, 29)}
        self.original = deepcopy(self.row)
        class Auth:
            def require_authenticated(self):
                return {'_id': 'owner', 'role': 'viewer'}
            def require_roles(self, *roles):
                return self.require_authenticated
        self.db = type('DB', (), {})()
        class Collection(FakeCollection):
            def find(self, *args, **kwargs):
                class Cursor(FakeCursor):
                    def sort(self, key, direction=1):
                        return super().sort([(key, direction)])
                return Cursor(super().find(*args, **kwargs).rows)
        self.db.job_submissions = Collection([self.row])
        app = FastAPI()
        app.include_router(create_submission_router(self.db, Auth()))
        self.client = ApiClient(app)

    def test_private_detail_nested_and_no_mutation(self):
        response = self.client.get('/api/submissions/fixture')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['created_at'], '2026-12-29T05:03:00+00:00')
        self.assertEqual(data['updated_at'], data['created_at'])
        self.assertEqual(data['analysis']['checked_at'], data['created_at'])
        self.assertEqual(data['timeline'][0]['at'], data['created_at'])
        self.assertEqual(data['published_at'], '2026-12-29T17:03:00+00:00')
        self.assertEqual(data['date_only'], '2026-12-29')
        self.assertEqual(data['content']['day'], '2026-12-29')
        self.assertIsNone(data['empty'])
        self.assertEqual(data['invalid'], 'not-a-date')
        self.assertNotIn('owner_id', data)
        self.assertEqual(self.db.job_submissions.rows, [self.original])

    def test_public_and_private_lists_use_same_utc_contract(self):
        for path in ('/api/published-jobs', '/api/submissions', '/api/admin/submissions?status=published'):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()['items'][0]['published_at'], '2026-12-29T17:03:00+00:00')
        response = self.client.get('/api/published-jobs/fixture')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['published_at'], '2026-12-29T17:03:00+00:00')

    def test_output_preserves_date_object_and_empty_invalid_values(self):
        data = output(self.row)
        self.assertIsInstance(data['date_only'], date)
        self.assertNotIsInstance(data['date_only'], datetime)
        self.assertEqual(self.row, self.original)
        for value in (None, '', 'invalid', '2026-12-29'):
            row = {'_id': 'empty', 'content': {}, 'published_at': value}
            self.assertEqual(output(row, public=True)['published_at'], value)


if __name__ == '__main__':
    unittest.main()
