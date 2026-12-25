"""Canonical filtering before LIMIT, corpus statistics unchanged, scoped keysets."""
import unittest
import test_bm25 as fixtures
from src.web.search_index import SearchIndex
from src.web.bm25 import ranked_search,cursor_encode

class CanonicalSearchTests(unittest.TestCase):
    def setUp(self):
        fixtures.BM25Tests.setUp(self)
        self.db.execute("ATTACH DATABASE ':memory:' AS canonicalmap")
        self.db.execute('CREATE TABLE canonicalmap.mapping(id INTEGER PRIMARY KEY,is_auto_canonical INT)')
        self.db.executemany('INSERT INTO canonicalmap.mapping VALUES(?,?)',[(1,0),(2,1),(3,1),(4,1)])
    def tearDown(self): fixtures.BM25Tests.tearDown(self)
    def test_filtered_rank_fills_page_and_preserves_historical_scores(self):
        raw,_=ranked_search(self.db,self.meta,'java',limit=10)
        found,scope=ranked_search(self.db,self.meta,'java',representative_only=True,limit=2)
        self.assertEqual([r['id'] for r in found],[3,2])
        scores={r['id']:r['score'] for r in raw}
        self.assertTrue(all(r['score']==scores[r['id']] for r in found))
        cursor=cursor_encode(scope,found[0]['score'],found[0]['id'])
        for changed in [dict(representative_only=False),dict(representative_only=True,mapping_run_id='other')]:
            with self.assertRaises(ValueError):ranked_search(self.db,self.meta,'java',after=cursor,**changed)
    def test_id_filter_before_limit(self):
        self.db.execute('ALTER TABLE jobs ADD COLUMN title_terms TEXT')
        self.db.execute("UPDATE jobs SET title_terms=' java '")
        sql,values=SearchIndex.statement(q='java',representative_only=True,limit=2)
        self.assertEqual(self.db.execute(sql,values).fetchall(),[(2,),(3,)])

if __name__=='__main__':unittest.main()
