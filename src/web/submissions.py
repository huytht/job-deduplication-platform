"""Owned submissions and bounded online comparison. No writes to research data."""
from datetime import datetime, timezone
import re
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError, PyMongoError

from src.normalization import normalize, digest
from src.web.auth import LoginLimiter, hash_password, normalize_username, validate_password

STAFF = ('reviewer', 'publisher', 'admin')
EDITABLE = {'draft', 'needs_changes'}
TRANSITIONS = {
    'start_review': ({'submitted'}, 'under_review', ('reviewer', 'admin')),
    'request_changes': ({'submitted', 'under_review', 'approved'}, 'needs_changes', ('reviewer', 'admin')),
    'approve': ({'submitted', 'under_review'}, 'approved', ('reviewer', 'admin')),
    'reject': ({'submitted', 'under_review'}, 'rejected', ('reviewer', 'admin')),
    'mark_duplicate': ({'submitted', 'under_review'}, 'duplicate', ('reviewer', 'admin')),
    'publish': ({'approved'}, 'published', ('publisher', 'admin')),
    'archive': ({'published'}, 'archived', ('publisher', 'admin')),
}
PLACEHOLDERS = {'phòng nhân sự', 'công ty', 'nhà tuyển dụng', '.', 'company confidential'}
YEARS = re.compile(r'\b(\d{1,2}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,2}(?:[.,]\d+)?)?)\s*năm\s+(?:kinh nghiệm|làm việc)\b|\bkinh nghiệm\s*(?:làm việc\s*)?(?:(?:từ|trên|ít nhất|tối thiểu|khoảng|hơn)\s+)?(\d{1,2}(?:[.,]\d+)?(?:\s*[-–]\s*\d{1,2}(?:[.,]\d+)?)?)\s*năm\b')


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Registration(Strict):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=10, max_length=128)


class Content(Strict):
    company_name: str = Field(default='', max_length=160)
    job_title: str = Field(default='', max_length=200)
    year: int = Field(default_factory=lambda: datetime.now().year, ge=1900, le=2100)
    job_industry: str = Field(default='', max_length=160)
    location: str = Field(default='', max_length=200)
    experience_level: str = Field(default='', max_length=120)
    salary: str = Field(default='', max_length=120)
    job_description: str = Field(default='', max_length=8000)
    requirements: str = Field(default='', max_length=6000)


class Draft(Strict):
    content: Content


class Edit(Draft):
    expected_version: int = Field(ge=1)


class Action(Strict):
    expected_version: int = Field(ge=1)
    action: Literal['analyze', 'submit', 'withdraw', 'start_review', 'request_changes', 'approve', 'reject', 'mark_duplicate', 'publish', 'archive']
    reason: str = Field(default='', max_length=1000)
    duplicate_of: str | None = Field(default=None, max_length=80)


def now():
    return datetime.now(timezone.utc)


def tokens(text):
    value = normalize(text) or ''
    return {w for w in ''.join(c if c.isalnum() or c in '+#' else ' ' for c in value).split() if any(c.isalnum() for c in w)}


def attributes(content):
    n = {k: normalize(v) if isinstance(v, str) else v for k, v in content.items()}
    n['experience_level'] = 'unresolved' if n.get('experience_level') == 'không' else n.get('experience_level')
    return n


def compare_content(left, right):
    a, b = attributes(left), attributes(right)
    fields = ('company_name', 'year', 'job_title', 'location', 'experience_level', 'job_description', 'requirements')
    exact = digest(*(a.get(k) for k in fields)) == digest(*(b.get(k) for k in fields))
    l = tokens(' '.join(str(a.get(k) or '') for k in ('job_title', 'job_description', 'requirements')))
    r = tokens(' '.join(str(b.get(k) or '') for k in ('job_title', 'job_description', 'requirements')))
    union = l | r
    score = len(l & r) / len(union) if union else 0.0
    flags = []
    for key, flag in [('location', 'location_diff'), ('experience_level', 'experience_diff')]:
        if a.get(key) and b.get(key) and a[key] != b[key] and 'unresolved' not in (a[key], b[key]):
            flags.append(flag)
    if any(v in (None, '', 'unresolved') for v in (a.get('experience_level'), b.get('experience_level'))):
        flags.append('experience_unresolved')
    def years(value):
        return {re.sub(r'\s+', '', (x or y).replace(',', '.').replace('–', '-')) for x, y in YEARS.findall(value or '')}
    ly, ry = years(a.get('requirements')), years(b.get('requirements'))
    if ly and ry and ly != ry:
        flags.append('requirement_exp_years_diff')
    if not a.get('requirements') or not b.get('requirements'):
        flags.append('requirements_missing')
    return {'jaccard': round(score, 6), 'exact_match': exact, 'flags': flags,
            'suggestion': 'review_needed' if flags else ('likely_duplicate' if score >= .8 else 'similar_content'),
            'shared_token_count': len(l & r), 'union_token_count': len(union)}


def check_complete(content):
    minimum = {'company_name': 2, 'job_title': 3, 'location': 2, 'experience_level': 2, 'job_description': 50, 'requirements': 20}
    invalid = [k for k, n in minimum.items() if len((normalize(content.get(k)) or '')) < n]
    if invalid:
        raise HTTPException(422, {'message': 'Bổ sung nội dung trước khi gửi kiểm tra.', 'fields': invalid})


def analyze(db, content):
    check_complete(content)
    key = normalize(content['company_name'])
    if key in PLACEHOLDERS:
        raise HTTPException(422, 'Cần tên công ty cụ thể để đối chiếu, không dùng tên giữ chỗ.')
    fields = {k: 1 for k in Content.model_fields}
    try:
        rows = list(db.jobs_clean.find({'company_key': key, 'year': content['year'], '$expr': {'$eq': ['$_id', '$exact_canonical_id']}}, fields).sort('_id', 1).limit(201).max_time_ms(1500))
        recent = list(db.job_submissions.find({'status': 'published', 'company_key': key, 'content.year': content['year']}, {'content': 1}).sort('_id', 1).limit(101).max_time_ms(1500))
    except PyMongoError as error:
        raise HTTPException(503, 'Nguồn đối chiếu đang bận. Thử lại, chưa có thay đổi trạng thái.') from error
    candidates = []
    for source, values in [('tinix', rows[:200]), ('submission', recent[:100])]:
        for row in values:
            original = row if source == 'tinix' else row['content']
            result = compare_content(content, original)
            if result['jaccard'] >= .6 or result['exact_match']:
                candidates.append({'reference': f'{source}:{row["_id"]}', 'content': {k: original.get(k, '') for k in Content.model_fields}, **result})
    candidates.sort(key=lambda r: (-r['jaccard'], r['reference']))
    return {'method': 'bounded_exact_jaccard_rules_v1', 'threshold': .8, 'candidates': candidates[:10],
            'scanned_tinix': min(len(rows), 200), 'scanned_published': min(len(recent), 100),
            'candidate_limit_reached': len(rows) > 200 or len(recent) > 100,
            'scope': 'same_normalized_company_and_year', 'checked_at': now(),
            'notice': 'Không có kết quả phù hợp không chứng minh tin là duy nhất. Đây không phải xác suất hoặc dự đoán Random Forest.'}


def _utc_timestamps(value):
    """MongoDB naive datetimes are UTC; preserve dates and other payload values."""
    if isinstance(value, datetime):
        instant = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return instant.isoformat()
    if isinstance(value, dict):
        return {key: _utc_timestamps(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_utc_timestamps(item) for item in value]
    return value


def output(row, public=False):
    if public:
        return _utc_timestamps({'id': row['_id'], 'content': row['content'], 'published_at': row.get('published_at')})
    return _utc_timestamps({'id': row['_id'], **{k: v for k, v in row.items() if k not in ('_id', 'owner_id')}})


def create_submission_router(db, auth):
    router = APIRouter()
    register_limit = LoginLimiter(limit=20, window_seconds=3600, max_keys=1)
    lock = Lock()  # Single Uvicorn worker, same constraint as existing decisions.

    @router.post('/api/auth/register', status_code=201)
    def register(body: Registration, request: Request):
        auth.require_same_origin(request)
        username = normalize_username(body.username)
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,63}', username) or not validate_password(body.password) or not body.display_name.strip():
            raise HTTPException(422, 'Tên đăng nhập cần 3–64 ký tự a–z, số, dấu chấm, gạch dưới hoặc gạch ngang.')
        with lock:
            if register_limit.retry_after('all'):
                raise HTTPException(429, 'Tạm đạt giới hạn đăng ký của bản demo. Vui lòng thử lại sau.')
            register_limit.record_failure('all')
            document = {'username': username, 'display_name': body.display_name.strip(), 'role': 'viewer', 'active': True,
                        'password_hash': hash_password(body.password), 'created_at': now(), 'updated_at': now(), 'password_changed_at': now()}
            try:
                result = db.app_users.insert_one(document)
            except DuplicateKeyError:
                raise HTTPException(409, 'Tên đăng nhập đã được sử dụng.')
        return {'user': auth.user_payload({**document, '_id': result.inserted_id}), 'message': 'Đăng ký thành công. Bạn có thể đăng nhập.'}

    @router.get('/api/published-jobs')
    def published(limit: int = Query(20, ge=1, le=50), after: str = Query('', max_length=40), q: str = Query('', max_length=80), location: str = Query('', max_length=80)):
        query = {'status': 'published'}
        if q.strip():
            query['$or'] = [{f'content.{key}': {'$regex': re.escape(q.strip()), '$options': 'i'}} for key in ('job_title', 'company_name', 'job_description')]
        if location.strip():
            query['content.location'] = {'$regex': re.escape(location.strip()), '$options': 'i'}
        if after:
            query['_id'] = {'$gt': after}
        rows = list(db.job_submissions.find(query, {'content': 1, 'published_at': 1}).sort('_id', 1).limit(limit + 1).max_time_ms(1500))
        return {'items': [output(r, True) for r in rows[:limit]], 'next_cursor': rows[limit-1]['_id'] if len(rows) > limit else None}

    @router.get('/api/published-jobs/{submission_id}')
    def published_detail(submission_id: str):
        row = db.job_submissions.find_one({'_id': submission_id, 'status': 'published'}, {'content': 1, 'published_at': 1})
        if not row:
            raise HTTPException(404, 'Không tìm thấy tin đã công bố.')
        return output(row, True)

    @router.post('/api/submissions', status_code=201)
    def create(body: Draft, request: Request, user=Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        with lock:
            if db.job_submissions.count_documents({'owner_id': user['_id']}) >= 200:
                raise HTTPException(429, 'Bản demo giới hạn 200 bản nháp/tin cho mỗi tài khoản.')
            content = body.content.model_dump()
            row = {'_id': uuid4().hex, 'owner_id': user['_id'], 'owner_username': user['username'], 'content': content,
                   'company_key': normalize(content['company_name']), 'status': 'draft', 'version': 1,
                   'created_at': now(), 'updated_at': now(), 'timeline': [{'action': 'create', 'actor': user['username'], 'at': now(), 'reason': ''}]}
            db.job_submissions.insert_one(row)
        return output(row)

    @router.get('/api/submissions')
    def mine(limit: int = Query(20, ge=1, le=50), after: str = Query('', max_length=40), status: str = Query('', max_length=30), user=Depends(auth.require_authenticated)):
        allowed_statuses = {'', 'all', 'draft', 'submitted', 'under_review', 'needs_changes', 'approved', 'published', 'duplicate', 'rejected', 'withdrawn', 'archived'}
        if status not in allowed_statuses:
            raise HTTPException(422, 'Trạng thái không hợp lệ.')
        query = {'owner_id': user['_id']}
        if status and status != 'all':
            query['status'] = status
        if after:
            query['_id'] = {'$gt': after}
        rows = list(db.job_submissions.find(query).sort('_id', 1).limit(limit + 1).max_time_ms(1500))
        return {'items': [output(r) for r in rows[:limit]], 'next_cursor': rows[limit-1]['_id'] if len(rows) > limit else None}

    @router.get('/api/admin/submissions')
    def queue(status: str = Query('submitted', max_length=30), limit: int = Query(30, ge=1, le=50), after: str = Query('', max_length=40), user=Depends(auth.require_roles(*STAFF))):
        if status not in {'all', 'draft', 'submitted', 'under_review', 'needs_changes', 'approved', 'published', 'duplicate', 'rejected', 'withdrawn', 'archived'}:
            raise HTTPException(422, 'Trạng thái không hợp lệ.')
        query = {} if status == 'all' else {'status': status}
        if after:
            query['_id'] = {'$gt': after}
        # Private drafts and withdrawn work do not belong in a staff queue.
        query['status'] = {'$nin': ['draft', 'withdrawn']} if status == 'all' else status
        if status in {'draft', 'withdrawn'}:
            raise HTTPException(403, 'Bản nháp riêng không thuộc hàng chờ quản trị.')
        rows = list(db.job_submissions.find(query).sort('_id', 1).limit(limit + 1).max_time_ms(1500))
        return {'items': [output(r) for r in rows[:limit]], 'next_cursor': rows[limit-1]['_id'] if len(rows) > limit else None}

    def owned(submission_id, user):
        row = db.job_submissions.find_one({'_id': submission_id})
        if not row or (row['owner_id'] != user['_id'] and (user['role'] not in STAFF or row['status'] in {'draft', 'withdrawn'})):
            raise HTTPException(404, 'Không tìm thấy tin hoặc bạn không có quyền xem.')
        return row

    def summary(query, scope):
        rows = db.job_submissions.aggregate([{'$match': query}, {'$group': {'_id': '$status', 'count': {'$sum': 1}}}], maxTimeMS=1500)
        values = {r['_id']: r['count'] for r in rows}
        return {'by_status': values, 'total': sum(values.values()), 'scope': scope, 'counts_are': 'current_state'}

    @router.get('/api/submission-summary')
    def mine_summary(user=Depends(auth.require_authenticated)):
        return summary({'owner_id': user['_id']}, 'own')

    @router.get('/api/admin/submission-summary')
    def staff_summary(user=Depends(auth.require_roles(*STAFF))):
        return summary({'status': {'$nin': ['draft', 'withdrawn']}}, 'staff_queue')

    @router.get('/api/submissions/{submission_id}')
    def detail(submission_id: str, user=Depends(auth.require_authenticated)):
        return output(owned(submission_id, user))

    def change(row, user, expected, updates, action, reason='', target=None):
        if len(row.get('timeline', [])) >= 1000:
            raise HTTPException(429, 'Tin đã đạt giới hạn lịch sử của bản demo. Liên hệ quản trị viên.')
        event = {'action': action, 'actor': user['username'], 'at': now(), 'reason': reason}
        if target:
            event['duplicate_of'] = target
        result = db.job_submissions.update_one({'_id': row['_id'], 'version': expected},
            {'$set': {**updates, 'updated_at': now()}, '$inc': {'version': 1}, '$push': {'timeline': event}})
        if result.matched_count != 1:
            raise HTTPException(409, 'Tin vừa thay đổi. Tải lại trước khi tiếp tục.')
        return output(db.job_submissions.find_one({'_id': row['_id']}))

    @router.patch('/api/submissions/{submission_id}')
    def edit(submission_id: str, body: Edit, request: Request, user=Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        with lock:
            row = owned(submission_id, user)
            if row['owner_id'] != user['_id'] or row['status'] not in EDITABLE:
                raise HTTPException(409, 'Chỉ chủ tin được sửa bản nháp hoặc tin đang yêu cầu bổ sung.')
            content = body.content.model_dump()
            return change(row, user, body.expected_version, {'content': content, 'company_key': normalize(content['company_name']), 'analysis': None}, 'edit')

    @router.post('/api/submissions/{submission_id}/actions')
    def action(submission_id: str, body: Action, request: Request, user=Depends(auth.require_authenticated)):
        auth.require_write(request, user)
        row = owned(submission_id, user)
        if row['version'] != body.expected_version:
            raise HTTPException(409, 'Tin vừa thay đổi. Tải lại trước khi tiếp tục.')
        act = body.action
        if act in {'submit', 'analyze', 'withdraw'}:
            if row['owner_id'] != user['_id']:
                raise HTTPException(403, 'Thao tác này dành cho chủ tin.')
            allowed = EDITABLE if act != 'withdraw' else EDITABLE | {'submitted'}
            if row['status'] not in allowed:
                raise HTTPException(409, 'Không thể thao tác ở trạng thái hiện tại.')
            if act == 'withdraw':
                return change(row, user, body.expected_version, {'status': 'withdrawn'}, act, body.reason.strip())
            analysis = analyze(db, row['content'])
            changes = {'analysis': analysis}
            if act == 'submit':
                changes['status'] = 'submitted'
            return change(row, user, body.expected_version, changes, act)
        before, after, roles = TRANSITIONS[act]
        if user['role'] not in roles:
            raise HTTPException(403, 'Vai trò hiện tại không được thực hiện thao tác này.')
        if row['owner_id'] == user['_id']:
            raise HTTPException(403, 'Không tự duyệt hoặc công bố tin do chính mình gửi.')
        if row['status'] not in before:
            raise HTTPException(409, 'Không thể chuyển trạng thái ở bước hiện tại.')
        if not body.reason.strip():
            raise HTTPException(422, 'Cần ghi lý do để lưu lịch sử xử lý.')
        updates = {'status': after}
        if act == 'mark_duplicate':
            options = {c['reference'] for c in (row.get('analysis') or {}).get('candidates', [])}
            if not body.duplicate_of or body.duplicate_of not in options:
                raise HTTPException(422, 'Chọn tin đối chiếu trong kết quả kiểm tra đã lưu.')
            updates['duplicate_of'] = body.duplicate_of
        if act == 'publish':
            updates['published_at'] = now()
        return change(row, user, body.expected_version, updates, act, body.reason.strip(), body.duplicate_of)

    return router
