# -*- coding: utf-8 -*-
"""F7 两库对账：以 MySQL 权威库为准，检查 MongoDB 派生库的差异。

对比三类差异：
- 缺档：MySQL 有、Mongo 没有（Outbox 没投到）
- 脏档：Mongo 有、MySQL 没有（误写或残留）
- 薪资差异 / 状态差异：两边同一工号但字段不一致

对账是"最终一致性"的兜底：平时靠 Outbox 同步，
万一 Worker 挂了，跑一次对账就能发现问题。
"""
from db import mysql_conn, mongo_db


def _mysql_snapshot():
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT e.emp_no, d.dept_name, e.salary, e.status, e.version
                FROM employee e JOIN department d ON e.dept_id = d.dept_id
            """)
            rows = cur.fetchall()
        return {r['emp_no']: {
            'dept_name': r['dept_name'],
            'salary': float(r['salary']),
            'status': r['status'],
            'version': r['version'],
        } for r in rows}
    finally:
        conn.close()


def _mongo_snapshot():
    mg = mongo_db()
    rows = mg.employee_wide.find({}, {'_id': 0})
    return {r['emp_no']: {
        'dept_name': r.get('dept_name'),
        'salary': float(r.get('salary') or 0),
        'status': r.get('status'),
        'deleted': r.get('deleted', False),
        'version': r.get('version'),
    } for r in rows}


def reconcile(verbose=True):
    """返回 (差异列表, 统计字典)。差异项: {emp_no, kind, detail}"""
    my = _mysql_snapshot()
    mo = _mongo_snapshot()
    diffs = []

    for emp_no in sorted(set(my) - set(mo)):
        diffs.append({'emp_no': emp_no, 'kind': '缺档',
                      'detail': 'MySQL 有但 MongoDB 没有（Outbox 未投影）'})

    for emp_no in sorted(set(mo) - set(my)):
        diffs.append({'emp_no': emp_no, 'kind': '脏档',
                      'detail': 'MongoDB 有但 MySQL 没有（疑似误写/残留）'})

    for emp_no in sorted(set(my) & set(mo)):
        m, o = my[emp_no], mo[emp_no]
        if abs(m['salary'] - o['salary']) > 0.01:
            diffs.append({'emp_no': emp_no, 'kind': '薪资差异',
                          'detail': 'MySQL=%.2f  MongoDB=%.2f' % (m['salary'], o['salary'])})
        mongo_status_ok = (o['status'] == m['status']) and (bool(o['deleted']) == (m['status'] == 0))
        if not mongo_status_ok:
            diffs.append({'emp_no': emp_no, 'kind': '状态差异',
                          'detail': 'MySQL status=%d  MongoDB status=%s deleted=%s'
                                    % (m['status'], o['status'], o['deleted'])})

    stats = {
        'mysql_count': len(my),
        'mongo_count': len(mo),
        'diff_count': len(diffs),
        'consistent': len(diffs) == 0,
    }

    if verbose:
        print('=' * 58)
        print('两库对账报告（以 MySQL 权威库为准）')
        print('=' * 58)
        print('MySQL 记录数: %d' % stats['mysql_count'])
        print('MongoDB 记录数: %d' % stats['mongo_count'])
        print('差异条数: %d' % stats['diff_count'])
        print('-' * 58)
        if not diffs:
            print('✅ 两库一致，最终一致性达成')
        else:
            for d in diffs:
                print('[%s] %s: %s' % (d['kind'], d['emp_no'], d['detail']))
        print('=' * 58)

    return diffs, stats


if __name__ == '__main__':
    reconcile()
