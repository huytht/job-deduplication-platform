"""Version-pinned, read-only canonical membership for historical search."""
import json
from pathlib import Path
import sqlite3

MAPPING_RUN='tinix-salary-v2-20261225'
REPRESENTATIVES=478693

class CanonicalMapping:
    def __init__(self,root): self.root=Path(root)
    def manifest(self):
        try:
            pointer=json.loads((self.root/'current.json').read_text())
            if pointer['mapping_run_id']!=MAPPING_RUN:return None
            path=self.root/'runs'/MAPPING_RUN
            m=json.loads((path/'manifest.json').read_text())
            if (m['mapping_run_id'],m['rows'],m['representatives'])!=(MAPPING_RUN,606878,REPRESENTATIVES):return None
            if not (path/'mapping.sqlite3').is_file():return None
            return m
        except (OSError,ValueError,KeyError,TypeError):return None
    def path(self):
        if not self.manifest():raise FileNotFoundError('Canonical mapping snapshot unavailable')
        return self.root/'runs'/MAPPING_RUN/'mapping.sqlite3'
    def attach(self,conn):
        conn.execute('ATTACH DATABASE ? AS canonicalmap',(self.path().resolve().as_uri()+'?mode=ro&immutable=1',))
    def flags(self,ids):
        if not ids:return {}
        c=sqlite3.connect(self.path().resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        try:return {r[0]:(r[1],bool(r[2])) for r in c.execute('SELECT id,canonical_id,is_auto_canonical FROM mapping WHERE id IN ('+','.join('?' for _ in ids)+')',ids)}
        finally:c.close()
