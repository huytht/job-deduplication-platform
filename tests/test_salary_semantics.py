import sys
import unittest
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from salary_semantics import salary_score, salary_status


class SalarySemanticsTests(unittest.TestCase):
    def test_placeholders(self):
        for value in (None, "", " \n", "Đang cập nhật", "CHƯA CẬP NHẬT", "None", "null", "n/a", "Không"):
            with self.subTest(value=value):
                self.assertEqual(salary_status(value), "missing_placeholder")
                self.assertEqual(salary_score(value), 0.0)

    def test_negotiable(self):
        for value in ("Thỏa thuận", "thoả thuận", "THƯƠNG LƯỢNG", "Cạnh tranh"):
            with self.subTest(value=value):
                self.assertEqual(salary_status(value), "negotiable")
                self.assertEqual(salary_score(value), 0.5)

    def test_quantified_is_not_monthly_currency_conversion(self):
        for value in ("10.000.000 - 15.000.000 VND", "2,000 USD", "500 EUR/year", "15 triệu"):
            self.assertEqual(salary_status(value), "quantified")
            self.assertEqual(salary_score(value), 1.0)

    def test_unparsed(self):
        self.assertEqual(salary_status("Theo chính sách công ty"), "other_unparsed")
        self.assertEqual(salary_score("Theo chính sách công ty"), 0.0)

    def test_unicode_and_whitespace(self):
        value = unicodedata.normalize("NFD", "  Thỏa\tthuận ")
        self.assertEqual(salary_status(value), "negotiable")


if __name__ == "__main__":
    unittest.main()
