"""Read-only matched HTTP benchmark; starts a temporary uncached API locally.

Run inside the Web container. No MongoDB writes or cache flush operations.
"""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time
from urllib.request import urlopen
from urllib.parse import quote
from uuid import uuid4

ROOT = Path('/work')
cached = 'http://127.0.0.1:8088'
uncached = 'http://127.0.0.1:18089'


def get(base, path):
    begin = time.perf_counter()
    with urlopen(base + path, timeout=30) as response:
        body = response.read()
        return (time.perf_counter() - begin) * 1000, response.headers.get('X-Tinix-Cache', 'BYPASS'), body


def main():
    env = {**os.environ, 'REDIS_URL': ''}
    server = subprocess.Popen(['uvicorn', 'src.web.app:app', '--host', '127.0.0.1',
                               '--port', '18089', '--workers', '1', '--log-level', 'error'],
                              env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    folder = ROOT/'outputs/benchmarks/redis_cache'/time.strftime('%Y%m%dT%H%M%S')
    folder.mkdir(parents=True, exist_ok=False)
    try:
        for attempt in range(100):
            try:
                get(uncached, '/')
                break
            except OSError:
                if server.poll() is not None:
                    raise RuntimeError('Temporary uncached API did not start')
                time.sleep(0.1)
        else:
            raise RuntimeError('Uncached API readiness timeout')
        clusters = json.loads(get(cached, '/api/auto-clusters?limit=1')[2])
        endpoints = ['/api/overview', '/api/companies?limit=50', '/api/auto-clusters?limit=80',
                     '/api/auto-clusters/' + quote(clusters[0]['cluster_id'], safe='')]
        rows, summaries = [], []
        for endpoint in endpoints:
            path = endpoint + ('&' if '?' in endpoint else '?') + '_bench=' + uuid4().hex
            cold_ms, cold_state, reference = get(cached, path)
            assert cold_state == 'MISS', cold_state
            for i in range(10):
                for mode in (['uncached', 'cached'] if i % 2 == 0 else ['cached', 'uncached']):
                    ms, state, body = get(cached if mode == 'cached' else uncached, path)
                    assert json.loads(body) == json.loads(reference), endpoint
                    assert mode != 'cached' or state == 'HIT', (endpoint, state)
                    rows.append({'endpoint': endpoint, 'repeat': i+1, 'mode': mode,
                                 'milliseconds': round(ms, 3), 'cache': state,
                                 'sha256': hashlib.sha256(body).hexdigest()})
            summary = {'endpoint': endpoint, 'cold_miss_ms': round(cold_ms, 3)}
            for mode in ['uncached', 'cached']:
                values = sorted(r['milliseconds'] for r in rows if r['endpoint'] == endpoint and r['mode'] == mode)
                summary[mode+'_p50_ms'] = round(statistics.median(values), 3)
                summary[mode+'_p95_ms'] = values[math.ceil(.95*len(values))-1]
            summaries.append(summary)
        with (folder/'trials.csv').open('w') as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
        (folder/'summary.json').write_text(json.dumps({'scope': 'Same-host sequential HTTP, warm MongoDB/OS cache, ten alternating pairs per endpoint. Includes HTTP but excludes public tunnel. No Spark speed or concurrent-load claim.',
            'trials': len(rows), 'equal_responses': True, 'cached_hits': 40, 'summary': summaries}, indent=2)+'\n')
        print(json.dumps({'output': str(folder), 'summary': summaries}, ensure_ascii=False, indent=2))
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__ == '__main__':
    main()
