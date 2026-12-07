# -*- coding: utf-8 -*-
"""Outbox 投影器：把 MySQL 的 outbox_event 事件投影到 MongoDB 派生库。

这是【唯一】允许写 MongoDB 的地方，保证 A3（派生库只读）成立。
幂等策略：以 emp_no 为过滤条件做 upsert——同一条事件重投多次，
结果文档一致，不会产生重复或脏数据。
"""
import json
from datetime import datetime


def _payload_of(event):
    p = event.get('payload')
    if isinstance(p, str):
        return json.loads(p)
    return dict(p or {})


def _refresh_dept_stats(mgdb, dept_name):
    """按部门重算统计，写入 dept_stats（报表秒开的秘密）。

    统计口径：在册（deleted=False）员工里再分在职/离职，
    薪资统计只算在职(status=1)的，避免离职人员拉低均值。
    """
    pipeline = [
        {'$match': {'dept_name': dept_name, 'deleted': False}},
        {'$group': {
            '_id': '$dept_name',
            'emp_count': {'$sum': 1},
            'active_count': {'$sum': {'$cond': [{'$eq': ['$status', 1]}, 1, 0]}},
            'avg_salary': {'$avg': {'$cond': [{'$eq': ['$status', 1]}, '$salary', None]}},
            'max_salary': {'$max': {'$cond': [{'$eq': ['$status', 1]}, '$salary', None]}},
            'min_salary': {'$min': {'$cond': [{'$eq': ['$status', 1]}, '$salary', None]}},
        }},
    ]
    rows = list(mgdb.employee_wide.aggregate(pipeline))
    if rows:
        r = rows[0]
        doc = {
            'dept_name': dept_name,
            'emp_count': r['emp_count'],
            'active_count': r['active_count'],
            'avg_salary': round(r['avg_salary'] or 0, 2),
            'max_salary': round(r['max_salary'] or 0, 2),
            'min_salary': round(r['min_salary'] or 0, 2),
            'updated_at': datetime.now(),
        }
    else:
        doc = {
            'dept_name': dept_name,
            'emp_count': 0, 'active_count': 0,
            'avg_salary': 0, 'max_salary': 0, 'min_salary': 0,
            'updated_at': datetime.now(),
        }
    mgdb.dept_stats.update_one({'dept_name': dept_name}, {'$set': doc}, upsert=True)


def refresh_all_stats(mgdb):
    """整批投影完成后，一次性重算所有部门统计（比逐条重算快一个数量级）。"""
    names = mgdb.employee_wide.distinct('dept_name', {'deleted': False})
    for name in names:
        _refresh_dept_stats(mgdb, name)
    return names


def apply_event(mgdb, event, refresh_stats=True):
    """投影单条事件。返回 (延迟毫秒, 部门名)，供测试统计 P50/P95 用。

    refresh_stats=False 时跳过部门统计重算，由调用方在整批处理完后
    统一调用 refresh_all_stats() 一次算完，避免每条事件都做全表聚合。
    """
    etype = event['event_type']
    emp_no = event['aggregate_id']
    payload = _payload_of(event)
    now = datetime.now()   # 与 MySQL 的 created_at 同为本地时间，避免时区差导致延迟为负

    common = {
        'synced_at': now,
        'last_event_id': event['event_id'],
        'last_event_type': etype,
    }

    if etype in ('CREATED', 'UPDATED', 'RESTORE'):
        # 全量快照 upsert：以 emp_no 为过滤条件 -> 幂等
        doc = {
            'emp_no': emp_no,
            'name': payload.get('name', ''),
            'dept_name': payload.get('dept_name', ''),
            'salary': float(payload.get('salary') or 0),
            'hire_date': payload.get('hire_date', ''),
            'status': int(payload.get('status', 1)),
            'version': int(payload.get('version', 0)),
            'deleted': False,
            'profile': payload.get('profile') or {},
        }
        doc.update(common)
        mgdb.employee_wide.update_one({'emp_no': emp_no}, {'$set': doc}, upsert=True)

    elif etype == 'DELETED':
        # 软删除：只翻转删除标记，不删文档（保留历史宽表供审计）
        mgdb.employee_wide.update_one(
            {'emp_no': emp_no},
            {'$set': {'deleted': True, 'status': 0,
                      'version': int(payload.get('version', 0))}},
            upsert=True,
        )
        # 补写 common 字段（上面 $set 已含部分，这里再补 last_event_*）
        mgdb.employee_wide.update_one({'emp_no': emp_no}, {'$set': common})

    else:
        raise ValueError('未知事件类型: %s' % etype)

    dept_name = payload.get('dept_name')
    if dept_name and refresh_stats:
        _refresh_dept_stats(mgdb, dept_name)

    # 审计日志：每次投影都留痕，TTL 90 天自动清理
    mgdb.op_log.insert_one({
        'emp_no': emp_no,
        'event_id': event['event_id'],
        'event_type': etype,
        'dept_name': dept_name,
        'ts': now,
        'detail': 'projected to employee_wide',
    })

    created = event.get('created_at')
    delay_ms = 0
    if isinstance(created, datetime):
        delay_ms = max(0, int((now - created).total_seconds() * 1000))
    return delay_ms, dept_name
