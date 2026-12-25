import unittest
import sqlite3
from src.search_terms import terms
from src.web.search_index import SearchIndex


class SearchIndexTests(unittest.TestCase):
    def test_unicode_language_tokens(self):
        self.assertEqual(terms('<b>C++</b> c# KẾ TOÁN kế'),['c#','c++','kế','toán'])
        self.assertEqual(terms('ke\u0302\u0301'),['kế'])

    def test_index_and_scan_identical(self):
        conn=sqlite3.connect(':memory:')
        conn.executescript('CREATE TABLE jobs(job_id INTEGER PRIMARY KEY,title_terms TEXT,company_key TEXT,location_key TEXT,industry TEXT,year INT); CREATE TABLE postings(term TEXT,job_id INT,PRIMARY KEY(term,job_id));')
        from src.search_terms import title_string
        for i,title,location in [(1,'Kế toán C++','hà nội'),(2,'Kế toán','hồ chí minh'),(3,'Java engineer','hà nội')]:
            conn.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',(i,title_string(title),'công ty_a',location,'IT',2026))
            conn.executemany('INSERT INTO postings VALUES(?,?)',[(t,i) for t in terms(title)])
        for kwargs in [dict(q='KẾ toán'),dict(q='c++'),dict(q='kế',location='HÀ NỘI'),dict(q='java',after=3),dict(q='kế',company='%'),dict(q='kế',company='_a'),dict(q='kế',year=2025)]:
            found=[]
            for scan in (False,True):
                sql,values=SearchIndex.statement(**kwargs,scan=scan);found.append(conn.execute(sql,values).fetchall())
            self.assertEqual(*found)
        sql,v=SearchIndex.statement(q='kế',location='HÀ NỘI');self.assertEqual(conn.execute(sql,v).fetchall(),[(1,)])
        conn.close()

    def test_query_budget(self):
        with self.assertRaises(ValueError):SearchIndex.statement(q='a b c d e f g h i')


if __name__=='__main__':unittest.main()
