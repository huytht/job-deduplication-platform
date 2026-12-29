"""Facet scope, current publication state and public bookmark routes."""
import unittest
from pathlib import Path
from fastapi import FastAPI

from src.web.auth import AuthService
from src.web.feed_filters import feed_filter_options
from src.web.product_api import create_product_router
from src.web.public_gateway import WRITE_PATHS
from test_product_api import ApiClient, FakeDatabase
from test_unified_jobs import Collection


class FeedOptionsTests(unittest.TestCase):
    def setUp(self):
        db = FakeDatabase()
        self.rows = db.job_submissions = Collection([
            {"_id": "a", "status": "published", "content": {
                "job_industry": "IT Phần mềm", "location": "Hà Nội", "year": 2027}},
            {"_id": "b", "status": "published", "content": {
                "job_industry": "IT phần mềm", "location": "12 Đường A", "year": 2027}},
            {"_id": "d", "status": "draft", "content": {
                "job_industry": "Private", "location": "Đà Nẵng", "year": 2029}},
        ])
        db.jobs_raw.rows.append({"job_industry": "Kế toán", "year": 2024})
        app = FastAPI()
        app.include_router(create_product_router(db, AuthService(db), Path("/tmp/no-feed-fixtures")))
        self.client = ApiClient(app)

    def test_public_filter_options(self):
        url = "/api/jobs-filters"
        self.assertEqual(self.client.get(url).json()["years"], [2024])
        both = self.client.get(url + "?source=all").json()
        self.assertEqual(both["years"], [2024, 2027])
        self.assertEqual(set(both["industries"]), {"Kế toán", "IT phần mềm"})
        published = self.client.get(url + "?source=published").json()
        self.assertEqual(published["industry_counts"], {"IT phần mềm": 2})
        self.assertEqual(published["locations"], ["Hà Nội"])
        self.assertEqual(published["education_options"], [])
        self.assertEqual(self.client.get(url + "?source=invalid").status_code, 422)

    def test_archiving_changes_choices_not_historical_cache(self):
        base = dict(industries=["IT phần mềm"], industry_counts={"IT phần mềm": 7367},
                    title_index_available=True, locations=["Huế"], years=[2024])
        result = feed_filter_options(self.rows, base)
        self.assertEqual(result["industry_counts"], {"IT phần mềm": 7369})
        self.rows.rows[0]["status"] = "archived"
        self.assertEqual(feed_filter_options(self.rows, base)["locations"], ["Huế"])
        self.assertEqual(base["industry_counts"], {"IT phần mềm": 7367})

    def test_bookmark_routes(self):
        for method in ("PUT", "DELETE"):
            for key in ("123", "published:abc_1", "published%3Aabc_1"):
                self.assertTrue(WRITE_PATHS[method].fullmatch("/api/saved-jobs/" + key))
            for key in ("published:", "published:1/2", "draft:123"):
                self.assertFalse(WRITE_PATHS[method].fullmatch("/api/saved-jobs/" + key))
