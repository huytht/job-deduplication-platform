import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('mongo_admin',Path(__file__).resolve().parents[1]/'docker/mongo_admin.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class MongoRedactionTests(unittest.TestCase):
 def test_plain_json_and_uri_secrets_removed(self):
  import json
  from urllib.parse import quote
  secret='fake-p@ss/"secret'
  text=' '.join([secret,json.dumps(secret)[1:-1],quote(secret,safe='')])
  cleaned=module.redact(text,[{'password':secret}])
  self.assertNotIn(secret,cleaned);self.assertEqual(cleaned.count('[REDACTED]'),3)
