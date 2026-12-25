"""Run in the pinned Spark image; no MongoDB connection or research writes."""
import csv
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'src/spark')]
AVAILABLE = importlib.util.find_spec('pyspark') is not None


@unittest.skipUnless(AVAILABLE, 'Requires the pinned Spark image')
class CanonicalMigrationSparkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pyspark.sql import SparkSession
        import canonical_mapping_sql as migration
        cls.migration = migration
        cls.spark = SparkSession.builder.master('local[1]').appName('Tinix-Migration-Fixtures').config('spark.ui.enabled', 'false').config('spark.sql.shuffle.partitions', '2').getOrCreate()
        cls.spark.sparkContext.setLogLevel('ERROR')

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_native_text_predicate_preserves_legacy_semantics(self):
        values = [None, '', ' \t\n', '\u00a0None\u3000', '\x1cnull\x1f', '\x08none', 'Đang cập nhật', 'Không', 'N/A', '0', 'Thỏa thuận', ' phúc lợi ']
        frame = self.spark.createDataFrame(list(enumerate(values)), 'id int, value string')
        from pyspark.sql import functions as F
        actual = frame.select('id', self.migration.has_legacy_text(F.col('value')).alias('present')).orderBy('id').collect()
        def old(value):
            if value is None:
                return False
            text = str(value).strip().lower()
            return bool(text) and text not in ('none', 'null', 'n/a', 'chưa cập nhật', 'không')
        self.assertEqual([r.present for r in actual], [old(v) for v in values])

    def test_csv_export_preserves_control_characters_and_quotes(self):
        values = ['\x08đồ da lage', '  Hà Nội  ', 'Công ty "A", B', 'hai\ndòng']
        frame = self.spark.createDataFrame(list(enumerate(values)), 'id int, label string')
        with tempfile.TemporaryDirectory(prefix='tinix-csv-fixture-') as folder:
            root = Path(folder)
            (root / 'sql').mkdir()
            self.migration.export_csv(frame, root, 'fixture.csv', ['id'])
            with (root / 'sql/fixture.csv').open(newline='') as handle:
                result = list(csv.DictReader(handle))
        self.assertEqual([r['label'] for r in result], values)

    def test_exact_comparison_detects_duplicate_multiplicities(self):
        left = self.spark.createDataFrame([(1,), (1,), (2,)], 'value int')
        right = self.spark.createDataFrame([(1,), (2,), (2,)], 'value int')
        result = self.migration.compare_frames(left, right)
        self.assertEqual((result['left_only'], result['right_only']), (1, 1))


if __name__ == '__main__':
    unittest.main()
