"""Source-backed bounded location suggestions, independent of MongoDB."""
import sqlite3
import unittest
from src.web.search_index import SearchIndex

class LocationSuggestionsTests(unittest.TestCase):
    def test_frequency_order_normalization_and_bound(self):
        db=sqlite3.connect(':memory:');db.execute('CREATE TABLE facets(field TEXT,value TEXT,count INT)')
        db.executemany('INSERT INTO facets VALUES(?,?,?)',[
            ('location','Hà Nội',100),('location','hà nội',80),('location','  Hồ  Chí Minh ',90),
            ('location','Đà Nẵng',70),('location','x'*90,1000),('job_industry','IT',5000)])
        index=SearchIndex('/tmp/no-index');index.connect=lambda:(db,{})
        self.assertEqual(index.location_suggestions(limit=2),['Hà Nội','Hồ Chí Minh'])
    def test_empty_locations_are_valid(self):
        db=sqlite3.connect(':memory:');db.execute('CREATE TABLE facets(field TEXT,value TEXT,count INT)')
        index=SearchIndex('/tmp/no-index');index.connect=lambda:(db,{})
        self.assertEqual(index.location_suggestions(),[])

class ProvinceOptionsTests(unittest.TestCase):
    def test_streets_districts_and_buildings_are_not_options(self):
        from src.web.province_labels import province_options
        rows=[('Hồ Chí Minh',10),('Hà Nội',5),('Quận 1, Hồ Chí Minh',100),
              ('Sailing Tower, 111A Pasteur, Ben Nghe Ward, District 1',90),
              ('198 Hoàng Văn Thụ Phường 9 Phú Nhuận',80)]
        self.assertEqual(province_options(rows),['Hồ Chí Minh','Hà Nội'])
    def test_unicode_aliases_and_whole_label_only(self):
        from src.web.province_labels import province_options,province_label
        self.assertEqual(province_label('Thành phố Hà Nội, Việt Nam'),'Hà Nội')
        self.assertEqual(province_label('TP.HCM'),'Hồ Chí Minh')
        self.assertEqual(province_label('Bà Rịa Vũng Tàu'),'Bà Rịa - Vũng Tàu')
        self.assertIsNone(province_label('123 Đường Hà Nội'))
        self.assertEqual(province_options([('Hà Nội',3),(' HÀ NỘI ',4),('Hồ Chí Minh',6)]),['Hà Nội','Hồ Chí Minh'])
    def test_historical_names_remain_separate_and_no_unobserved_options(self):
        from src.web.province_labels import province_options
        self.assertEqual(province_options([('Bình Dương',10),('Hồ Chí Minh',20)]),['Hồ Chí Minh','Bình Dương'])

if __name__=='__main__':unittest.main(verbosity=2)
