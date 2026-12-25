// Bootstrap on an existing unauthenticated local database.
// The operator supplies `accounts` via stdin; passwords never belong in this file.
const admin = db.getSiblingDB('admin');
const tinix = db.getSiblingDB('tinix');
const viewDefinitions = [
  ['v_company_analytics', 'company_analytics', [{$project: {_id: 0}}]],
  ['v_auto_clusters', 'auto_clusters', [{$project: {_id: 1, company_name: 1,
    year: 1, cluster_type: 1, cluster_size: 1, canonical_id: 1, canonical_title: 1,
    has_it: 1, chain_guarded: 1, mean_jaccard: 1}}]],
  ['v_job_quality', 'jobs_clean', [{$project: {_id: 1, company_key: 1, year: 1,
    job_industry: 1, quality_flags: 1, exact_canonical_id: 1}}]],
];
for (const [name, source, pipeline] of viewDefinitions) {
  if (tinix.getCollectionInfos({name}).length) throw new Error('View already exists: ' + name);
  tinix.createView(name, source, pipeline);
}
const privilege = (collection, actions) => ({resource: {db: 'tinix', collection}, actions});
const readCollections = ['jobs_raw', 'jobs_clean', 'duplicate_candidates',
  'auto_clusters', 'company_analytics', 'review_decisions', 'review_publication'];
admin.createRole({role: 'tinix_viewer_role', privileges: viewDefinitions.map(
  ([name]) => privilege(name, ['find'])), roles: []});
admin.createRole({role: 'tinix_reviewer_role', privileges: [
  ...readCollections.map(name => privilege(name, ['find'])),
  privilege('review_decisions', ['insert', 'update']),
], roles: []});
admin.createRole({role: 'tinix_publisher_role', privileges: [
  ...['jobs_clean', 'review_decisions', 'review_publication'].map(name => privilege(name, ['find'])),
  privilege('review_publication', ['insert', 'update']),
], roles: []});
admin.createRole({role: 'tinix_web_role', privileges: [
  privilege('canonical_mapping', ['find']),
  ...['jobs_raw', 'auto_clusters', 'company_analytics'].map(name => privilege(name, ['collStats'])),
], roles: [
  {role: 'tinix_reviewer_role', db: 'admin'},
  {role: 'tinix_publisher_role', db: 'admin'},
]});
// ETL needs collection/index creation and staging rename/drop within these two DBs.
// It has no admin/user-management permissions or access to other application DBs.
admin.createRole({role: 'tinix_etl_role', privileges: [], roles: [
  {role: 'readWrite', db: 'tinix'}, {role: 'readWrite', db: 'tinix_milestone0'},
]});
for (const account of accounts) {
  admin.createUser({user: account.user, pwd: account.password,
    roles: [{role: account.role, db: 'admin'}]});
}
print('Created three read-only views, five application roles and service accounts.');
