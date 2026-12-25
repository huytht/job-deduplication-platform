// Add exactly one find privilege; preserve all existing roles and privileges.
const a = db.getSiblingDB('admin');
const role = a.getRole('tinix_web_role');
if (!role) throw new Error('Missing existing tinix_web_role');
a.grantPrivilegesToRole('tinix_web_role', [{resource:{db:'tinix',collection:'canonical_mapping'},actions:['find']}]);
print('Granted tinix_web_role find on tinix.canonical_mapping only.');
