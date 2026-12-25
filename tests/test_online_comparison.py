import unittest
from fastapi import HTTPException
from src.web.submissions import compare_content, tokens, check_complete, analyze

BASE=dict(company_name='Công ty A',job_title='Kỹ sư C++',year=2026,location='Hà Nội',experience_level='3 năm',job_description='Phát triển phần mềm.',requirements='Từ 3 năm kinh nghiệm làm việc.')


class ComparisonTests(unittest.TestCase):
    def test_normalized_exact(self):
        result=compare_content(BASE,{**BASE,'job_title':' <b>KỸ SƯ C++</b> '})
        self.assertTrue(result['exact_match']);self.assertEqual(result['jaccard'],1)

    def test_attributes_block(self):
        result=compare_content(BASE,{**BASE,'location':'Đà Nẵng','experience_level':'5 năm','requirements':'Từ 5 năm kinh nghiệm làm việc.'})
        self.assertFalse(result['exact_match'])
        self.assertEqual(set(result['flags']),{'location_diff','experience_diff','requirement_exp_years_diff'})
        self.assertEqual(result['suggestion'],'review_needed')

    def test_unknown_not_zero(self):
        result=compare_content(BASE,{**BASE,'experience_level':'Không'})
        self.assertIn('experience_unresolved',result['flags'])
        self.assertNotIn('experience_diff',result['flags'])

    def test_unicode_and_languages(self):
        self.assertEqual(tokens('C++ / C# dữ_liệu'),{'c++','c#','dữ','liệu'})
        self.assertEqual(compare_content({}, {})['jaccard'],0)

    def test_empty_requires_input(self):
        with self.assertRaises(HTTPException) as ctx:check_complete({})
        self.assertEqual(ctx.exception.status_code,422)

    def test_bounded_coverage_is_reported(self):
        content={**BASE,'job_description':'Mô tả phát triển phần mềm và phối hợp cùng đồng nghiệp để xây dựng sản phẩm.'}
        class Cursor:
            def __init__(self,rows):self.rows=rows
            def sort(self,*args):return self
            def limit(self,n):self.rows=self.rows[:n];return self
            def max_time_ms(self,n):return self
            def __iter__(self):return iter(self.rows)
        class Collection:
            def __init__(self,rows):self.rows=rows
            def find(self,*args):return Cursor(self.rows)
        class DB:pass
        db=DB();db.jobs_clean=Collection([{'_id':n,**content} for n in range(201)]);db.job_submissions=Collection([])
        result=analyze(db,content)
        self.assertTrue(result['candidate_limit_reached'])
        self.assertEqual(result['scanned_tinix'],200)
        self.assertEqual(len(result['candidates']),10)
        self.assertIn('không chứng minh',result['notice'].lower())


if __name__=='__main__':unittest.main()
