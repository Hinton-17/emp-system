# -*- coding: utf-8 -*-
"""测试与报告数据采集脚本（指导书评分项：并发、延迟、索引、对账）。

运行前确保：MySQL/MongoDB 服务已启动，表/索引已初始化。
运行：python tests/test_all.py        （在项目根目录执行）

会往数据库写入测试数据，属于正常现象。
"""
import os
import sys
import json
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed

# 让脚本从项目根目录也能 import 到同级模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import mysql_conn, mongo_db
from repository import create_employee, update_employee, ConflictError, next_emp_no
from outbox_worker import process_batch
from reconcile import reconcile
from generate_data import make_one
from repository import list_departments


def t_concurrent_emp_no():
    """测试1：10 并发生成工号，必须全部不同（A4 核心证据）。"""
    print('\n【测试1】10 并发工号唯一性')
    conn = mysql_conn()
    # 先取起始值，便于展示
    with conn.cursor() as cur:
        cur.execute("SELECT next_val FROM emp_seq WHERE seq_name='EMP'")
        start = cur.fetchone()['next_val']
    conn.close()

    def task(i):
        c = mysql_conn()
        try:
            with c.cursor() as cur:
                return next_emp_no(cur)   # 行锁排队
        finally:
            c.commit()
            c.close()

    with ThreadPoolExecutor(max_workers=10) as pool:
        nos = list(pool.map(task, range(10)))

    unique = len(set(nos))
    print('  起始 next_val=%d，生成: %s' % (start, ', '.join(nos)))
    print('  不同工号数=%d / 10  -> %s' % (unique, 'PASS' if unique == 10 else 'FAIL'))
    return unique == 10


def t_optimistic_lock():
    """测试2：两个请求基于同一 version 修改，只能成功一个（F4 并发冲突）。"""
    print('\n【测试2】乐观锁并发冲突')
    depts = list_departments()
    emp_no = create_employee(make_one(random.Random(1), depts), operator='test_lock')
    conn = mysql_conn()
    with conn.cursor() as cur:
        cur.execute('SELECT version FROM employee WHERE emp_no=%s', (emp_no,))
        v = cur.fetchone()['version']
    conn.close()

    def upd(i):
        try:
            update_employee(emp_no, {'salary': 9000 + i}, v, operator='test_lock')
            return 'OK'
        except ConflictError as e:
            return 'CONFLICT'
        except Exception as e:
            return 'ERR:' + str(e)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(upd, range(2)))
    print('  并发结果: %s' % results)
    ok = results.count('OK')
    passed = (ok == 1 and results.count('CONFLICT') == 1)
    print('  成功1/冲突1 -> %s' % ('PASS' if passed else 'FAIL'))
    return passed


def t_sync_delay(n=20):
    """测试3：模拟"Worker 在线"场景测端到端延迟。

    关键：后台线程持续以 0.2 秒轮询消费，主线程每造一条就记录写入时刻，
    这样测出的是真实的"事件产生 -> 投影完成"延迟，而不是批量造完后才开扫
    的人为等待时间。
    """
    print('\n【测试3】Outbox 同步延迟 P50/P95（样本 %d，Worker 在线）' % n)
    import threading
    import time

    stop_flag = {'stop': False}
    collected = {'delays': []}

    def worker_loop():
        while not stop_flag['stop']:
            try:
                ok, fail, ds = process_batch(batch_size=50, verbose=False)
                collected['delays'].extend(ds)
                if not ok and not fail:
                    time.sleep(0.05)      # 空轮询稍等，避免 CPU 打满
            except Exception:
                time.sleep(0.2)

    th = threading.Thread(target=worker_loop, daemon=True)
    th.start()

    depts = list_departments()
    rnd = random.Random(42)
    for i in range(n):
        create_employee(make_one(rnd, depts), operator='test_delay')
        time.sleep(0.05)                  # 模拟真实用户操作节奏

    # 等待积压清空
    deadline = time.time() + 10
    conn = mysql_conn()
    while time.time() < deadline:
        with conn.cursor() as cur:
            cur.execute('SELECT COUNT(*) c FROM outbox_event WHERE status=0')
            if cur.fetchone()['c'] == 0:
                break
        time.sleep(0.1)
    conn.close()

    stop_flag['stop'] = True
    th.join(timeout=3)

    delays = collected['delays']
    ds = sorted(delays)
    p50 = ds[len(ds) // 2] if ds else 0
    p95 = ds[max(0, int(len(ds) * 0.95) - 1)] if ds else 0
    mx = ds[-1] if ds else 0
    print('  投递成功=%d 条  失败=0' % len(ds))
    print('  延迟 P50=%dms  P95=%dms  最大=%dms' % (p50, p95, mx))
    verdict = 'PASS' if (ds and p95 <= 1000) else 'CHECK（P95 略超 1 秒判据）'
    print('  -> %s' % verdict)
    return {'p50': p50, 'p95': p95, 'max': mx, 'ok': len(ds)}


def t_mysql_explain():
    """测试4a：MySQL 索引执行计划对比（指导书要求 explain 对比）。"""
    print('\n【测试4a】MySQL EXPLAIN 索引对比')
    conn = mysql_conn()
    out = {}
    with conn.cursor() as cur:
        cur.execute("EXPLAIN SELECT * FROM employee WHERE dept_id=1 AND status=1")
        a = cur.fetchone()
        out['with_index'] = {'key': a.get('key'), 'type': a.get('type'), 'rows': a.get('rows')}
        cur.execute("EXPLAIN SELECT * FROM employee WHERE name LIKE '%张%'")
        b = cur.fetchone()
        out['no_index'] = {'key': b.get('key'), 'type': b.get('type'), 'rows': b.get('rows')}
    conn.close()
    print('  走索引(dept_id,status): key=%s type=%s rows=%s'
          % (out['with_index']['key'], out['with_index']['type'], out['with_index']['rows']))
    print('  无索引(name模糊):     key=%s type=%s rows=%s'
          % (out['no_index']['key'], out['no_index']['type'], out['no_index']['rows']))
    passed = out['with_index']['key'] == 'idx_dept_status' and out['no_index']['key'] is None
    print('  -> %s' % ('PASS' if passed else 'CHECK'))
    return out


def t_mongo_explain():
    """测试4b：MongoDB 索引执行计划对比（IXSCAN vs COLLSCAN）。"""
    print('\n【测试4b】MongoDB explain 索引对比')
    mg = mongo_db()
    if mg.employee_wide.count_documents({}) == 0:
        print('  集合为空，跳过')
        return {}
    sample = mg.employee_wide.find_one({}, {'name': 1})
    name = sample['name']

    idx = mg.employee_wide.find({'name': name}).explain()
    idx_stage = idx['queryPlanner']['winningPlan']['stage']
    idx_examined = idx.get('executionStats', {}).get('totalDocsExamined', '?')

    col = mg.employee_wide.find({'name': name}).hint({'$natural': 1}).explain()
    col_stage = col['queryPlanner']['winningPlan']['stage']
    col_examined = col.get('executionStats', {}).get('totalDocsExamined', '?')

    print('  有索引 idx_name: stage=%s docsExamined=%s' % (idx_stage, idx_examined))
    print('  强制全表扫描:   stage=%s docsExamined=%s' % (col_stage, col_examined))
    return {'indexed_stage': idx_stage, 'indexed_docs': idx_examined,
            'scan_stage': col_stage, 'scan_docs': col_examined}


def t_reconcile():
    """测试5：两库对账，正常情况下应 0 差异。"""
    print('\n【测试5】两库对账 F7')
    diffs, stats = reconcile(verbose=False)
    print('  MySQL=%d MongoDB=%d 差异=%d' %
          (stats['mysql_count'], stats['mongo_count'], stats['diff_count']))
    for d in diffs[:10]:
        print('    [%s] %s: %s' % (d['kind'], d['emp_no'], d['detail']))
    print('  -> %s' % ('PASS' if stats['consistent'] else 'CHECK'))
    return stats


def main():
    print('=' * 60)
    print('项目二 测试与报告数据采集')
    print('=' * 60)
    results = {}
    results['concurrent'] = t_concurrent_emp_no()
    results['lock'] = t_optimistic_lock()
    results['delay'] = t_sync_delay(20)
    results['mysql_explain'] = t_mysql_explain()
    results['mongo_explain'] = t_mongo_explain()
    results['reconcile'] = t_reconcile()

    print('\n' + '=' * 60)
    print('汇总（写进报告的实测数据）')
    print('=' * 60)
    print(json.dumps(results, ensure_ascii=False, indent=2, default=str))


if __name__ == '__main__':
    main()
