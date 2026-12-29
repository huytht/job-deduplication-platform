"""Read-only, bounded published-first composition of the historical jobs feed."""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from pymongo.errors import PyMongoError

from src.search_terms import fold, terms
from src.web.industry_labels import industry_key
from src.web.job_filter_fields import experience, normalized, salary

CARD_FIELDS = ('job_title', 'company_name', 'year', 'job_industry', 'location',
               'experience_level', 'salary')
CURSOR_ERROR = 'Mốc trang không hợp lệ hoặc bộ lọc/phiên chỉ mục đã thay đổi. Tìm lại từ trang đầu.'


def _utc(value):
    if not isinstance(value, datetime):
        return None
    return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None
            else value.astimezone(timezone.utc)).isoformat()


def _encode(scope, phase, boundary):
    return base64.urlsafe_b64encode(json.dumps([scope, phase, boundary], separators=(',', ':')).encode()).decode().rstrip('=')


def _decode(value, scope):
    try:
        data = json.loads(base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True))
        if not isinstance(data, list) or len(data) != 3 or data[0] != scope:
            raise ValueError()
        _, phase, boundary = data
        if phase == 'p':
            if not isinstance(boundary, list) or len(boundary) != 2 or not all(isinstance(x, str) for x in boundary):
                raise ValueError()
            if not boundary[1] or len(boundary[1]) > 80:
                raise ValueError()
            instant = datetime.fromisoformat(boundary[0])
            if instant.tzinfo is None:
                raise ValueError()
        elif phase != 'h' or not isinstance(boundary, str) or not boundary or len(boundary) > 240:
            raise ValueError()
        return phase, boundary
    except (ValueError, TypeError, UnicodeError, OverflowError) as error:
        raise HTTPException(400, CURSOR_ERROR) from error


def _matches(content, filters):
    mode = filters['search_mode']
    q = filters['q'].strip()
    if q:
        if mode in ('bm25', 'title_terms'):
            if not terms(q) or not set(terms(q)).issubset(terms(content.get('job_title') or '')):
                return False
        elif not any(q.casefold() in str(content.get(field) or '').casefold()
                     for field in ('job_title', 'company_name', 'job_description')):
            return False
    for field, name in [('company_name', 'company'), ('location', 'location')]:
        expected = filters[name].strip()
        if expected:
            actual = str(content.get(field) or '')
            if mode == 'contains':
                if expected.casefold() not in actual.casefold():
                    return False
            elif fold(expected) not in fold(actual):
                return False
    if filters['industry'].strip() and industry_key(content.get('job_industry')) != industry_key(filters['industry']):
        return False
    if filters['year'] is not None and content.get('year') != filters['year']:
        return False
    if filters['salary_band'] and filters['salary_band'] not in salary(content.get('salary'))[1]:
        return False
    if filters['experience_band'] and filters['experience_band'] not in experience(content.get('experience_level'))[1]:
        return False
    if filters['education'] and normalized(content.get('education_level')) != normalized(filters['education']):
        return False
    return True


def _published(db, filters, boundary, count):
    query = {'status': 'published'}
    if boundary:
        instant = datetime.fromisoformat(boundary[0])
        query['$or'] = [{'published_at': {'$lt': instant}},
                        {'published_at': instant, '_id': {'$gt': boundary[1]}}]
    projection = {f'content.{field}': 1 for field in CARD_FIELDS}
    if filters['search_mode'] == 'contains' and filters['q'].strip():
        projection['content.job_description'] = 1
    if filters['education']:
        projection['content.education_level'] = 1
    projection['published_at'] = 1
    cursor = None
    rows = []
    try:
        cursor = db.job_submissions.find(query, projection).sort([('published_at', -1), ('_id', 1)]).batch_size(128).max_time_ms(5000)
        for row in cursor:
            content = row.get('content') or {}
            published_at = _utc(row.get('published_at'))
            if not published_at or not _matches(content, filters):
                continue
            card = {field: content.get(field) for field in CARD_FIELDS}
            card.update(id=str(row['_id']), source='published', published_at=published_at)
            rows.append((card, [published_at, str(row['_id'])]))
            if len(rows) == count:
                break
    except PyMongoError as error:
        raise HTTPException(503, 'Tìm kiếm đang bận. Thử lại sau.') from error
    finally:
        if cursor is not None:
            cursor.close()
    return rows


def unified_jobs(db, title_index, historical, *, source, filters, after, limit, peek_pages):
    keys = terms(filters['q'])
    if filters['search_mode'] in ('title_terms', 'bm25') and len(keys) > 8:
        raise HTTPException(422, 'Nhập tối đa 8 từ khóa tiêu đề hoặc chọn tìm trong nội dung.')
    scope_data = [1, source, filters, limit, title_index.manifest(), title_index.mapping.manifest()]
    scope = hashlib.sha256(json.dumps(scope_data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
    phase, boundary = _decode(after, scope) if after is not None else ('p', None)
    if source == 'published' and phase != 'p':
        raise HTTPException(400, CURSOR_ERROR)
    effective_peek = min(peek_pages, 4 if limit <= 20 else 3)
    window = limit * (1 + effective_peek)
    entries = []
    if phase == 'p':
        entries = [(card, _encode(scope, 'p', key))
                   for card, key in _published(db, filters, boundary, window + 1)]
    historical_meta = None
    if source == 'all' and len(entries) < window + 1:
        historical_meta = historical(**filters, after=boundary if phase == 'h' else None,
                                     limit=window + 1 - len(entries), peek_pages=0,
                                     _with_cursors=True)
        entries.extend((card, _encode(scope, 'h', key))
                       for card, key in zip(historical_meta['items'], historical_meta['_item_cursors']))
    items = [card for card, _ in entries[:limit]]
    payload = {
        'mapping_run_id': filters['mapping_run_id'],
        'representative_only': filters['representative_only'],
        'representative_filter_semantics': 'historical_only; before_pagination; BM25 statistics use all 606878 historical documents',
        'source': source,
        'items': items,
        'next_cursor': entries[limit - 1][1] if len(entries) > limit else None,
        'search_semantics': filters['search_mode'],
        'index_run': historical_meta['index_run'] if historical_meta else None,
    }
    if peek_pages:
        payload.update(page_cursors=[entries[step * limit - 1][1]
                                     for step in range(1, effective_peek + 1)
                                     if len(entries) > step * limit],
                       has_more_after_peek=len(entries) > window,
                       window_count=min(len(entries), window))
    return payload
