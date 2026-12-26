"""Serving parser boundaries and SQL filters execute before pagination/ranking."""
import sqlite3
import unittest
import tempfile
import json
from pathlib import Path
from src.web.job_filter_fields import salary,experience,sql_predicates,JobFilterFields
from src.web.search_index import SearchIndex
from src.web.bm25 import ranked_search,cursor_encode

class FilterFieldsTests(unittest.TestCase):
    def test_salary_currency_period_unknown(self):
        for raw,status in [('1000 - 2000 USD MONTH','unsupported_currency'),('10000000 VND YEAR','unsupported_period'),('10.000.000 VND','unsupported_period')]:
            self.assertEqual(salary(raw),(status,[]))
        self.assertEqual(salary('Đang cập nhật'),('unknown',['unknown']))
        self.assertEqual(salary('Thương lượng'),('negotiable',['negotiable']))
        self.assertEqual(salary('10m VND MONTH'),('unknown',['unknown']))
        self.assertEqual(salary("You'll love it"),('unknown',['unknown']))
        self.assertEqual(salary('10 - 15 triệu'),('missing_currency',[]))
    def test_salary_boundaries(self):
        self.assertEqual(salary('20000000 VND MONTH')[1],['20_30'])
        self.assertEqual(salary('10000000 - 20000000 VND MONTH')[1],['10_20','20_30'])
        self.assertEqual(salary('30000000 VND MONTH')[1],['gte30'])
        self.assertEqual(salary('20000000 - 10000000 VND MONTH')[0],'unknown')
    def test_experience(self):
        self.assertEqual(experience('Không'),('unknown',['unknown']))
        self.assertEqual(experience('Không yêu cầu kinh nghiệm')[1],['no_experience'])
        self.assertEqual(experience('Dưới 1 năm')[1],['lt1'])
        self.assertEqual(experience('3 năm')[1],['3_5'])
        self.assertEqual(experience('1 - 3 năm')[1],['1_3','3_5'])
        self.assertEqual(experience('0,5 năm')[1],['lt1'])
        self.assertEqual(experience('Yêu cầu ứng viên có kinh nghiệm')[0],'unknown')
    def test_unavailable_and_stale_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=JobFilterFields(root/'product_job_filters')
            self.assertFalse(store.options()['advanced_filters_available'])
            store.root.mkdir();(root/'search_index').mkdir();snapshot=store.root/'runs'/'test';snapshot.mkdir(parents=True)
            (store.root/'current.json').write_text(json.dumps({'run_id':'test'}))
            (root/'search_index'/'current.json').write_text(json.dumps({'run_id':'index'}))
            (snapshot/'manifest.json').write_text(json.dumps({'index_run':'index','version':2,'parser_policy_version':1,'rows':606878}))
            with self.assertRaises(FileNotFoundError):store.connect()
            self.assertFalse(store.options()['advanced_filters_available'])
    def fixture(self):
        c=sqlite3.connect(':memory:');c.executescript("CREATE TABLE jobs(job_id INTEGER PRIMARY KEY,title_terms TEXT,company_key TEXT,location_key TEXT,industry TEXT,year INT,title_length INT); CREATE TABLE postings(term TEXT,job_id INT,tf INT);CREATE TABLE term_stats(term TEXT,df INT); ATTACH ':memory:' AS jobfilters;CREATE TABLE jobfilters.members(job_id INT,field TEXT,band TEXT);")
        for i in range(1,7):
            c.execute("INSERT INTO jobs VALUES(?,' python ','','','IT',2024,1)",(i,));c.execute("INSERT INTO postings VALUES('python',?,1)",(i,))
            c.execute("INSERT INTO jobfilters.members VALUES(?,'salary_band',?)",(i,'20_30' if i>=4 else 'lt10'))
            c.execute("INSERT INTO jobfilters.members VALUES(?,'education','đại học')",(i,))
        c.execute("INSERT INTO term_stats VALUES('python',6)")
        return c
    def test_sql_filter_before_limit_and_keyset(self):
        c=self.fixture();kwargs=dict(q='python',salary_band='20_30',education='ĐẠI HỌC',limit=2)
        sql,v=SearchIndex.statement(**kwargs);self.assertEqual([r[0] for r in c.execute(sql,v)],[4,5])
        sql,v=SearchIndex.statement(**kwargs,after=5);self.assertEqual([r[0] for r in c.execute(sql,v)],[6])
    def test_browse_matches_scan_for_combined_filters_and_pages(self):
        db = self.fixture()
        self.addCleanup(db.close)
        db.executescript("""
            CREATE INDEX jobfilters.member_filter ON members(field,band,job_id);
            ATTACH ':memory:' AS canonicalmap;
            CREATE TABLE canonicalmap.mapping(id INTEGER PRIMARY KEY,is_auto_canonical INT);
            INSERT INTO canonicalmap.mapping SELECT job_id,job_id%2 FROM jobs;
            INSERT INTO jobfilters.members VALUES (4,'experience_band','1_3'),
                (5,'experience_band','1_3'),(6,'experience_band','3_5');
            UPDATE jobs SET industry='it' WHERE job_id=5;
        """)
        for fields in (
            dict(experience_band='1_3'),
            dict(education='ĐẠI HỌC', experience_band='1_3'),
            dict(salary_band='20_30', education='ĐẠI HỌC', experience_band='1_3'),
            dict(salary_band='20_30', representative_only=True),
            dict(salary_band='unknown'),
        ):
            for after in (0, 4, 6):
                args = dict(fields, year=2024, industry='IT', industry_values=['IT','it'],
                            after=after, limit=2)
                query, values = SearchIndex.statement(**args)
                reference = SearchIndex.statement(**args, scan=True)
                self.assertEqual(db.execute(query, values).fetchall(),
                                 db.execute(*reference).fetchall())
                plan = db.execute('EXPLAIN QUERY PLAN ' + query, values).fetchall()
                self.assertTrue(any('member_filter' in r[-1] for r in plan), plan)

    def test_bm25_filter_and_scope(self):
        c=self.fixture();meta={'run_id':'test','rows':6,'title_average_length':1}
        rows,scope=ranked_search(c,meta,'python',salary_band='20_30',limit=2)
        self.assertEqual([r['id'] for r in rows],[4,5]);cursor=cursor_encode(scope,rows[-1]['score'],5)
        second,_=ranked_search(c,meta,'python',salary_band='20_30',after=cursor)
        self.assertEqual([r['id'] for r in second],[6])
        with self.assertRaises(ValueError):ranked_search(c,meta,'python',salary_band='lt10',after=cursor)
        with self.assertRaises(ValueError):ranked_search(c,meta,'python',salary_band='20_30',education='khác',after=cursor)
if __name__=='__main__':unittest.main()
