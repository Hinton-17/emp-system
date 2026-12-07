# -*- coding: utf-8 -*-
"""MySQL 写侧仓储：所有写操作都集中在这里。

铁律（对应指导书约束）：
- A1 事务边界只覆盖 MySQL；绝不在同一个请求里直接双写 MySQL + MongoDB。
- A2 每次写业务表，必须在【同一个事务】里再写一条 outbox_event。
- A4 工号只能由 MySQL 的 emp_seq 表生成（行锁，10 并发不重号）。
- A5 MySQL 内部多表（employee / salary_log / outbox_event）同事务。

MongoDB 一个字都不在这里写——那是 outbox_worker 的事。
"""
import json
from datetime import date
from db import mysql_conn


# ---------- 字段白名单校验（F3 要求） ----------
CREATE_REQUIRED = {'name', 'dept_id', 'salary', 'hire_date'}
CREATE_ALLOWED = CREATE_REQUIRED | {'profile'}
UPDATE_ALLOWED = {'name', 'dept_id', 'salary', 'hire_date', 'profile'}


def _check_fields(data, allowed, required=()):
    data = dict(data)
    unknown = set(data) - set(allowed)
    if unknown:
        raise ValueError('非法字段: %s（白名单: %s）' % (sorted(unknown), sorted(allowed)))
    missing = set(required) - set(data)
    if missing:
        raise ValueError('缺少必填字段: %s' % sorted(missing))
    return data


def _norm_profile(profile):
    """profile 允许传 dict 或 JSON 字符串，统一转成 dict。"""
    if profile is None:
        return {}
    if isinstance(profile, dict):
        return profile
    try:
        return json.loads(profile)
    except Exception:
        raise ValueError('profile 必须是 JSON 对象或 JSON 字符串')


def _snapshot(cur, emp_no):
    """读员工全量快照（含部门名），作为 Outbox 事件 payload。

    Decimal -> float，date -> 'YYYY-MM-DD'，JSON 列 -> dict，
    保证 json.dumps 不会报错。
    """
    cur.execute("""
        SELECT e.emp_no, e.name, d.dept_name, e.salary, e.hire_date,
               e.status, e.version, e.profile
        FROM employee e JOIN department d ON e.dept_id = d.dept_id
        WHERE e.emp_no = %s
    """, (emp_no,))
    r = cur.fetchone()
    if not r:
        return None
    profile = r.get('profile')
    if isinstance(profile, str):
        profile = json.loads(profile) if profile else {}
    return {
        'emp_no': r['emp_no'],
        'name': r['name'],
        'dept_name': r['dept_name'],
        'salary': float(r['salary']),
        'hire_date': r['hire_date'].isoformat() if isinstance(r['hire_date'], date) else str(r['hire_date']),
        'status': r['status'],
        'version': r['version'],
        'profile': profile or {},
    }


def _emit(cur, emp_no, event_type, snapshot, operator='system'):
    """在同一个事务里写一条 Outbox 事件（A2）。"""
    payload = dict(snapshot)
    payload['operator'] = operator
    cur.execute("""
        INSERT INTO outbox_event(aggregate_id, event_type, payload, status, retry_count)
        VALUES (%s, %s, %s, 0, 0)
    """, (emp_no, event_type, json.dumps(payload, ensure_ascii=False)))


def next_emp_no(cur):
    """用 emp_seq 行锁生成工号：SELECT ... FOR UPDATE 锁住这一行，
    10 个并发线程会排队，保证不重号（A4）。"""
    cur.execute("SELECT next_val FROM emp_seq WHERE seq_name='EMP' FOR UPDATE")
    val = cur.fetchone()['next_val']
    cur.execute("UPDATE emp_seq SET next_val = next_val + 1 WHERE seq_name='EMP'")
    return 'EMP%d' % val


def list_departments():
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT dept_id, dept_name, manager FROM department ORDER BY dept_id")
            return cur.fetchall()
    finally:
        conn.close()


def create_employee(data, operator='system'):
    """F3 新增员工。返回工号。

    事务内依次：行锁生成工号 -> INSERT employee -> 读快照 -> INSERT outbox。
    任何一步失败，conn.rollback() 全部回滚，绝不留半条数据。
    """
    data = _check_fields(data, CREATE_ALLOWED, CREATE_REQUIRED)
    profile = _norm_profile(data.get('profile'))
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            emp_no = next_emp_no(cur)                       # A4：权威库生成工号
            cur.execute("""
                INSERT INTO employee(emp_no, name, dept_id, salary, hire_date, status, version, profile)
                VALUES (%s, %s, %s, %s, %s, 1, 0, %s)
            """, (emp_no, data['name'], data['dept_id'], data['salary'],
                  data['hire_date'], json.dumps(profile, ensure_ascii=False)))
            snap = _snapshot(cur, emp_no)                   # 读回完整快照
            _emit(cur, emp_no, 'CREATED', snap, operator)   # A2：同事务写事件
        conn.commit()
        return emp_no
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def update_employee(emp_no, data, expect_version, operator='system'):
    """F4 修改员工：带乐观锁 + 薪资流水。

    - expect_version 是前端/读库看到的版本号；
    - WHERE version=%s 更新，若 rowcount=0 说明被别人改过 -> 抛冲突异常；
    - 薪资变化时在【同一事务】写一条 salary_log，旧值留痕。
    """
    data = _check_fields(data, UPDATE_ALLOWED)
    if not data:
        raise ValueError('没有要修改的字段')
    profile_changed = 'profile' in data
    if profile_changed:
        data['profile'] = _norm_profile(data['profile'])

    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT salary, version, profile FROM employee WHERE emp_no=%s
            """, (emp_no,))
            old = cur.fetchone()
            if not old:
                raise LookupError('员工不存在: %s' % emp_no)
            if old['version'] != expect_version:
                raise ConflictError(
                    '并发冲突：你看到的是 v%s，库里已是 v%s，请刷新后重试'
                    % (expect_version, old['version'])
                )

            old_salary = float(old['salary'])
            new_salary = float(data.get('salary', old_salary))
            salary_changed = abs(new_salary - old_salary) > 1e-6

            # 构造 UPDATE：只更新出现的字段，profile 单独转成 JSON 字符串
            sets, args = [], []
            for k in ('name', 'dept_id', 'salary', 'hire_date'):
                if k in data:
                    sets.append('%s=%%s' % k)
                    args.append(data[k])
            if profile_changed:
                sets.append('profile=%s')
                args.append(json.dumps(data['profile'], ensure_ascii=False))
            sets.append('version = version + 1')
            args.extend([emp_no, expect_version])

            cur.execute("UPDATE employee SET %s WHERE emp_no=%%s AND version=%%s" % ', '.join(sets), args)
            if cur.rowcount != 1:
                raise ConflictError('并发冲突：更新未生效，请刷新后重试')

            if salary_changed:
                cur.execute("""
                    INSERT INTO salary_log(emp_no, old_salary, new_salary, operator)
                    VALUES (%s, %s, %s, %s)
                """, (emp_no, old_salary, new_salary, operator))

            snap = _snapshot(cur, emp_no)
            _emit(cur, emp_no, 'UPDATED', snap, operator)
        conn.commit()
        return snap
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def set_status(emp_no, status, expect_version, operator='system'):
    """F5 软删除(status=0) 与 恢复(status=1)。同样带乐观锁。"""
    event_type = 'DELETED' if status == 0 else 'RESTORE'
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE employee SET status=%s, version=version+1 "
                        "WHERE emp_no=%s AND version=%s", (status, emp_no, expect_version))
            if cur.rowcount != 1:
                cur.execute("SELECT version FROM employee WHERE emp_no=%s", (emp_no,))
                cur_v = cur.fetchone()
                raise ConflictError('并发冲突：库里已是 v%s，请刷新后重试'
                                    % (cur_v['version'] if cur_v else '不存在'))
            snap = _snapshot(cur, emp_no)
            _emit(cur, emp_no, event_type, snap, operator)
        conn.commit()
        return snap
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


class ConflictError(Exception):
    """乐观锁并发冲突，供上层捕获后给用户友好提示（F4 要求）。"""
    pass
