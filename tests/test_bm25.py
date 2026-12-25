"""Ranking math, Unicode and keyset scope independently of MongoDB."""
import math
import sqlite3
import unittest
from collections import Counter
from src.search_terms import tokens
from src.web.bm25 import ranked_search, term_score, cursor_encode


class BM25Tests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.executescript('CREATE TABLE jobs(job_id INTEGER PRIMARY KEY,title_length INT,company_key TEXT,location_key TEXT,industry TEXT,year INT); CREATE TABLE postings(term TEXT,job_id INT,tf INT,PRIMARY KEY(term,job_id)); CREATE TABLE term_stats(term TEXT PRIMARY KEY,df INT,total_tf INT);')
        self.titles={1:'Java Java backend',2:'Java backend tại Hà Nội',3:'Java Java backend',4:'Kế toán C++ C#'}
        for i,title in self.titles.items():
            words=tokens(title);self.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',(i,len(words),'công ty_a','hà nội' if i!=2 else 'hồ chí minh','IT',2026))
            self.db.executemany('INSERT INTO postings VALUES(?,?,?)',[(t,i,f) for t,f in Counter(words).items()])
        self.db.execute('INSERT INTO term_stats SELECT term,count(*),sum(tf) FROM postings GROUP BY term')
        self.meta={'run_id':'test','rows':4,'title_average_length':sum(len(tokens(t)) for t in self.titles.values())/4}
    def tearDown(self):self.db.close()
    def test_scores_match_independent_reference(self):
        rows,_=ranked_search(self.db,self.meta,'JAVA backend')
        self.assertEqual([r['id'] for r in rows],[1,3,2])
        for row in rows:
            words=tokens(self.titles[row['id']]);total=0
            for word in ['java','backend']:
                freq=words.count(word);df=sum(word in tokens(t) for t in self.titles.values())
                total+=math.log(1+(4-df+.5)/(df+.5))*freq*2.2/(freq+1.2*(.25+.75*len(words)/self.meta['title_average_length']))
            self.assertAlmostEqual(row['score'],total,places=12)
    def test_tf_saturation_and_rarity(self):
        a=term_score(1,10,10,10,100);b=term_score(2,10,10,10,100)
        self.assertGreater(b,a);self.assertLess(b,2*a)
        self.assertGreater(term_score(1,10,10,1,100),a)
    def test_ties_cursor_and_scope(self):
        first,scope=ranked_search(self.db,self.meta,'java backend',limit=1)
        cursor=cursor_encode(scope,first[0]['score'],first[0]['id'])
        remaining,_=ranked_search(self.db,self.meta,'java backend',after=cursor)
        self.assertEqual([r['id'] for r in remaining],[3,2])
        for kwargs in [{'q':'java'},{'q':'java backend','location':'Hà Nội'}]:
            with self.assertRaises(ValueError):ranked_search(self.db,self.meta,after=cursor,**kwargs)
        with self.assertRaises(ValueError):ranked_search(self.db,{**self.meta,'run_id':'next'},'java backend',after=cursor)
    def test_filters_and_literal_wildcards(self):
        rows,_=ranked_search(self.db,self.meta,'java',location='HÀ NỘI');self.assertEqual([r['id'] for r in rows],[1,3])
        for kwargs in [{'company':'%'},{'year':2025},{'industry':'Other'}]:
            self.assertEqual(ranked_search(self.db,self.meta,'java',**kwargs)[0],[])
    def test_tokens_and_unknown(self):
        self.assertEqual(tokens('C++ c# C++'),['c++','c#','c++'])
        self.assertEqual([r['id'] for r in ranked_search(self.db,self.meta,'KẾ toán')[0]],[4])
        self.assertEqual(ranked_search(self.db,self.meta,'java missingtoken')[0],[])
    def test_invalid_queries_and_cursors(self):
        for q in ['', '!!!', 'a b c d e f g h i']:
            with self.assertRaises(ValueError):ranked_search(self.db,self.meta,q)
        for cursor in ['bad','e30',cursor_encode('wrong',float('nan'),1)]:
            with self.assertRaises(ValueError):ranked_search(self.db,self.meta,'java',after=cursor)

if __name__=='__main__':unittest.main()
