// Run once/idempotently using docker/mongo_admin.py --file this-file.
// Extends only the existing Web service role and creates product-only indexes.
const a = db.getSiblingDB('admin');
const t = db.getSiblingDB('tinix');
const role = a.getRole('tinix_web_role', {showPrivileges: true});
if (!role) throw new Error('Bootstrap MongoDB RBAC first');
const names = ['app_users', 'app_sessions', 'app_saved_jobs', 'job_submissions'];
const privileges = role.privileges.filter(p => !(p.resource.db === 'tinix' && names.includes(p.resource.collection)));
for (const name of names) {
  privileges.push({resource: {db: 'tinix', collection: name}, actions: ['find', 'insert', 'update', 'remove']});
}
a.updateRole('tinix_web_role', {privileges, roles: role.roles});
t.app_users.createIndex({username: 1}, {unique: true});
t.app_sessions.createIndex({expires_at: 1}, {expireAfterSeconds: 0});
t.app_sessions.createIndex({user_id: 1});
t.app_saved_jobs.createIndex({user_id: 1, job_id: 1}, {unique: true});
t.app_saved_jobs.createIndex({user_id: 1, saved_at: -1});
t.job_submissions.createIndex({owner_id: 1, _id: 1});
t.job_submissions.createIndex({status: 1, _id: 1});
t.job_submissions.createIndex({status: 1, published_at: -1, _id: 1});
t.job_submissions.createIndex({company_key: 1, 'content.year': 1, status: 1});
print('Product collection indexes and Web role are ready.');
