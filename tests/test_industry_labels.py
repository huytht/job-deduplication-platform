"""Industry display groups and exact alias filtering without modifying raw data."""
import unittest
import json
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
from fastapi import FastAPI
from src.web.industry_labels import industry_key, aliases_for, grouped_industries
from src.web.search_index import SearchIndex
from src.web.bm25 import ranked_search
from src.web.auth import AuthService
from src.web.product_api import create_product_router
import test_bm25
import test_product_api

class IndustryTests(unittest.TestCase):
    def test_filter_options_share_one_load_and_follow_snapshot_changes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            outputs = root / 'outputs'
            labels = outputs / 'product/job_filters.json'
            labels.parent.mkdir(parents=True)
            labels.write_text(json.dumps(dict(industries=['IT'], years=[2024])))
            for folder, filename in [('search_index','search.sqlite3'),
                                     ('product_job_filters','filters.sqlite3')]:
                snapshot = outputs / folder / 'runs' / 'a'
                snapshot.mkdir(parents=True)
                (outputs / folder / 'current.json').write_text('{"run_id":"a"}')
                (snapshot / filename).touch()
                (snapshot / 'manifest.json').touch()
            db = test_product_api.FakeDatabase()
            router = create_product_router(db, AuthService(db), root)
            endpoint = next(r.endpoint for r in router.routes if r.path == '/api/jobs-filters')
            with (patch.object(SearchIndex, 'manifest', return_value={'run_id':'a'}),
                  patch.object(SearchIndex, 'industry_counts', return_value={'IT': 1}),
                  patch('src.web.job_filter_fields.JobFilterFields.options',
                        return_value={'advanced_filters_available':True}),
                  patch.object(SearchIndex, 'location_suggestions',
                               side_effect=[OSError(), ['Huế'], ['Hà Nội']]) as locations):
                self.assertFalse(endpoint()['title_index_available'])
                with ThreadPoolExecutor(5) as pool:
                    results = list(pool.map(lambda _: endpoint()['locations'], range(10)))
                self.assertEqual(results, [['Huế']] * 10)
                self.assertEqual(locations.call_count, 2)
                labels.write_text(json.dumps(dict(industries=['IT'], years=[2024, 2025])))
                self.assertEqual(endpoint()['years'], [2024, 2025])
                self.assertEqual(endpoint()['locations'], ['Hà Nội'])
                self.assertEqual(locations.call_count, 3)

    def test_group_case_unicode_whitespace_and_sum(self):
        counts={'IT Phần mềm':5405,'IT phần mềm':1962,' IT  phần mềm ':3,'CNTT':7,'IT':2}
        labels, grouped=grouped_industries(list(counts),counts)
        self.assertEqual(grouped['IT phần mềm'],7370)
        self.assertEqual(len(labels),3)
        self.assertEqual(sum(grouped.values()),sum(counts.values()))
        self.assertNotEqual(industry_key('CNTT'),industry_key('IT phần mềm'))
    def test_allow_list_keeps_other_source_alias_counts(self):
        labels,c=grouped_industries(['IT phần mềm'],{'IT phần mềm':1962,'IT Phần mềm':5405,'Other':8})
        self.assertEqual(labels,['IT phần mềm']);self.assertEqual(c,{'IT phần mềm':7367})
    def test_aliases_are_exact_and_unknown_label_is_literal(self):
        self.assertEqual(aliases_for('IT PHẦN MỀM',['IT Phần mềm','IT phần mềm','IT']),['IT Phần mềm','IT phần mềm'])
        self.assertEqual(aliases_for("IT' OR 1=1 --",['IT']),["IT' OR 1=1 --"])
    def test_sql_title_and_bm25_include_both_source_labels(self):
        fixture=test_bm25.BM25Tests();fixture.setUp();db=fixture.db;self.addCleanup(db.close)
        db.execute('ALTER TABLE jobs ADD COLUMN title_terms TEXT')
        db.execute("UPDATE jobs SET title_terms=' java '")
        db.execute("UPDATE jobs SET industry='IT Phần mềm' WHERE job_id=1")
        db.execute("UPDATE jobs SET industry='IT phần mềm' WHERE job_id=2")
        labels=['IT Phần mềm','IT phần mềm']
        for scan in (False,True):
            sql,args=SearchIndex.statement(q='java',industry='IT phần mềm',industry_values=labels,scan=scan)
            self.assertEqual(db.execute(sql,args).fetchall(),[(1,),(2,)])
        rows,_=ranked_search(db,fixture.meta,'java',industry='IT phần mềm',industry_values=labels)
        self.assertEqual({r['id'] for r in rows},{1,2})
    def test_mongo_contains_and_fallback_filter_list(self):
        db=test_product_api.FakeDatabase()
        db.jobs_raw.rows.extend([{'_id':1,'id':1,'job_industry':'IT Phần mềm'},{'_id':2,'id':2,'job_industry':'IT phần mềm'},{'_id':3,'id':3,'job_industry':'IT'}])
        app=FastAPI();app.include_router(create_product_router(db,AuthService(db),Path('/tmp/tinix-industry-no-index')))
        client=test_product_api.ApiClient(app)
        data=client.get('/api/jobs',params={'industry':'IT PHẦN MỀM'}).json()
        self.assertEqual([x['id'] for x in data['items']],[1,2])
        choices=client.get('/api/jobs-filters').json()['industries']
        self.assertEqual(choices,['IT','IT phần mềm'])

if __name__=='__main__':unittest.main(verbosity=2)
