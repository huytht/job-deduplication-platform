"""Live RBAC checks using temporary documents, cleaned in finally by admin.

Run in the Spark tools container with .secrets mounted read-only at
/run/tinix-secrets. Does not change existing application documents.
"""
import json
from pathlib import Path
import uuid

from pymongo import MongoClient
from pymongo.errors import OperationFailure


accounts = json.loads(Path('/run/tinix-secrets/accounts.json').read_text())
clients = {}
probe = '__rbac_probe_' + uuid.uuid4().hex


def connect(name):
    a = next(a for a in accounts if a['user'] == 'tinix_' + name)
    client = MongoClient('mongodb://mongo:27017', username=a['user'],
                         password=a['password'], authSource='admin',
                         serverSelectionTimeoutMS=10000)
    clients[name] = client
    return client


def denied(label, operation):
    try:
        operation()
    except OperationFailure as error:
        assert error.code == 13, (label, error.code)
        print('PASS denied:', label)
        return
    raise AssertionError('Unexpected access: ' + label)


admin = connect('admin')
try:
    anonymous = MongoClient('mongodb://mongo:27017', serverSelectionTimeoutMS=10000)
    clients['anonymous'] = anonymous
    denied('anonymous read jobs_raw', lambda: anonymous.tinix.jobs_raw.find_one())
    viewer = connect('viewer')
    for name in ['v_company_analytics', 'v_auto_clusters', 'v_job_quality']:
        assert viewer.tinix[name].find_one() is not None
        print('PASS view read:', name)
    denied('viewer read source jobs_raw', lambda: viewer.tinix.jobs_raw.find_one())
    denied('viewer read source company_analytics', lambda: viewer.tinix.company_analytics.find_one())
    denied('viewer write decisions', lambda: viewer.tinix.review_decisions.insert_one({'_id': probe}))
    reviewer = connect('reviewer')
    reviewer.tinix.review_decisions.insert_one({'_id': probe, 'reason': 'RBAC probe'})
    reviewer.tinix.review_decisions.update_one({'_id': probe}, {'$set': {'reason': 'updated'}})
    assert reviewer.tinix.review_decisions.find_one({'_id': probe})['reason'] == 'updated'
    print('PASS reviewer insert/update own temporary decision')
    denied('reviewer delete decisions', lambda: reviewer.tinix.review_decisions.delete_one({'_id': probe}))
    denied('reviewer write jobs_clean', lambda: reviewer.tinix.jobs_clean.update_one({'_id': -1}, {'$set': {'probe': True}}))
    denied('reviewer publish', lambda: reviewer.tinix.review_publication.insert_one({'_id': probe}))
    publisher = connect('publisher')
    publisher.tinix.review_publication.insert_one({'_id': probe})
    publisher.tinix.review_publication.update_one({'_id': probe}, {'$set': {'probe': True}})
    print('PASS publisher temporary publication insert/update')
    denied('publisher edit decisions', lambda: publisher.tinix.review_decisions.update_one({'_id': probe}, {'$set': {'probe': True}}))
    web = connect('web')
    assert web.tinix.jobs_raw.estimated_document_count() == 606878
    web.tinix.auto_clusters.estimated_document_count()
    web.tinix.company_analytics.estimated_document_count()
    denied('web write jobs_raw', lambda: web.tinix.jobs_raw.update_one({'_id': -1}, {'$set': {'probe': True}}))
    denied('web delete decision', lambda: web.tinix.review_decisions.delete_one({'_id': probe}))
    assert web.tinix.canonical_mapping.find_one({'run_id':'tinix-salary-v2-20261225'}) is not None
    denied('web write canonical_mapping', lambda: web.tinix.canonical_mapping.update_one({'_id':probe},{'$set':{'probe':True}},upsert=True))
    denied('viewer read canonical_mapping', lambda: viewer.tinix.canonical_mapping.find_one())
    denied('reviewer read canonical_mapping', lambda: reviewer.tinix.canonical_mapping.find_one())
    print('PASS web read/count authorized; mapping find-only')
    etl = connect('etl')
    assert etl.tinix.jobs_clean.find_one() is not None
    source, target = probe + '_staging', probe + '_published'
    etl.tinix[source].insert_one({'_id': probe})
    etl.tinix[source].create_index('probe')
    etl.tinix[source].rename(target, dropTarget=True)
    assert etl.tinix[target].find_one()['_id'] == probe
    print('PASS ETL staging/index/rename in tinix')
    denied('ETL user administration', lambda: etl.admin.command('usersInfo', 1))
    denied('ETL other database write', lambda: etl.rbac_unrelated.probe.insert_one({'_id': probe}))
finally:
    admin.tinix.review_decisions.delete_one({'_id': probe})
    admin.tinix.review_publication.delete_one({'_id': probe})
    for name in [probe + '_staging', probe + '_published']:
        admin.tinix.drop_collection(name)
    for client in clients.values():
        client.close()
    print('Temporary RBAC data cleaned.')
