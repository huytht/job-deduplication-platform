import importlib.util,json,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('setup',ROOT/'deploy/setup-state.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class DeployTests(unittest.TestCase):
 def test_proxy(self):
  text=m.nginx('jobs.example.org','secret',True)
  for needle in ['listen 443 ssl','X-Tinix-Proxy secret','X-Forwarded-Proto $scheme','return 301 https://','location ^~ /.well-known/acme-challenge/']:self.assertIn(needle,text)
 def test_state_rerun(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);bundle=root/'bundle';(bundle/'outputs').mkdir(parents=True)
   cmd=['python3',str(ROOT/'deploy/setup-state.py'),str(bundle),'jobs.example.org']
   subprocess.run(cmd,cwd=root,check=True)
   conf=(root/'deploy/state/config.json').read_bytes()
   (root/'deploy/state/outputs/new').touch()
   subprocess.run(cmd,cwd=root,check=True)
   self.assertEqual(conf,(root/'deploy/state/config.json').read_bytes())
   self.assertTrue((root/'deploy/state/outputs/new').exists())
   self.assertEqual((root/'deploy/state/web.env').stat().st_mode&0o777,0o600)
   self.assertNotEqual(subprocess.run(cmd[:-1]+['other.example.org'],cwd=root,capture_output=True).returncode,0)
 def test_bundle_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'sha256.json').write_text(json.dumps({'mongo.archive.gz':'bad'}));(root/'mongo.archive.gz').touch()
   self.assertNotEqual(subprocess.run(['python3',str(ROOT/'deploy/verify-bundle.py'),d],capture_output=True).returncode,0)
 def test_compose(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);(root/'state').mkdir()
   for name in ['mongo','web']:(root/'state'/(name+'.env')).touch()
   (root/'compose.yml').write_bytes((ROOT/'deploy/compose.yml').read_bytes())
   p=subprocess.run(['docker','compose','-f',str(root/'compose.yml'),'config','--format','json'],check=True,capture_output=True)
   c=json.loads(p.stdout)['services']
   self.assertNotIn('ports',c['mongo']);self.assertNotIn('ports',c['redis'])
   self.assertEqual(c['web']['ports'][0]['host_ip'],'127.0.0.1')
 def test_shell(self):subprocess.run(['bash','-n',str(ROOT/'deploy/run-all.sh'),str(ROOT/'deploy/renew-certificates.sh')],check=True)
if __name__=='__main__':unittest.main()
