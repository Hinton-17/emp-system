# -*- coding: utf-8 -*-
"""修复 department 表部门名乱码，并同步修正 MongoDB 派生库。

背景：最初建表时若在编码不匹配的终端里执行 SQL，
中文部门名会变成"鎶?湳閮"这类乱码且不可逆。
本脚本直接按 dept_id 重写正确的中文名，然后同步宽表。

运行：python sql/04_fix_dept_names.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import mysql_conn, mongo_db

# dept_id -> 正确的部门名
FIX = {
    1: ('技术部', '张经理'),
    2: ('市场部', '李经理'),
    3: ('人事部', '王经理'),
    4: ('财务部', '赵经理'),
}


def main():
    conn = mysql_conn()
    print('=== 修复前 ===')
    with conn.cursor() as cur:
        cur.execute('SELECT dept_id, dept_name, manager FROM department ORDER BY dept_id')
        for r in cur.fetchall():
            print('  ', r)

    with conn.cursor() as cur:
        for dept_id, (name, mgr) in FIX.items():
            cur.execute('UPDATE department SET dept_name=%s, manager=%s WHERE dept_id=%s',
                        (name, mgr, dept_id))
    conn.commit()

    print('\n=== 修复后（MySQL）===')
    with conn.cursor() as cur:
        cur.execute('SELECT dept_id, dept_name, manager FROM department ORDER BY dept_id')
        rows = cur.fetchall()
        for r in rows:
            print('  ', r)
    conn.close()

    # 同步到 MongoDB 宽表：按 dept_id 反查旧名不可行（已覆盖），
    # 改用员工表 JOIN 得到正确部门名后回写宽表
    conn2 = mysql_conn()
    with conn2.cursor() as cur:
        cur.execute("""
            SELECT e.emp_no, d.dept_name
            FROM employee e JOIN department d ON e.dept_id = d.dept_id
        """)
        mapping = {r['emp_no']: r['dept_name'] for r in cur.fetchall()}
    conn2.close()

    mg = mongo_db()
    n = 0
    for emp_no, dept_name in mapping.items():
        mg.employee_wide.update_one({'emp_no': emp_no},
                                    {'$set': {'dept_name': dept_name}})
        n += 1

    # 重算部门统计
    from projection import _refresh_dept_stats
    for name, _ in FIX.values():
        _refresh_dept_stats(mg, name)

    # 清理残留的乱码部门统计记录（重写部门名后会留下旧名的那条）
    valid = [name for name, _ in FIX.values()]
    removed = mg.dept_stats.delete_many({'dept_name': {'$nin': valid}})
    if removed.deleted_count:
        print('已清理残留部门统计 %d 条' % removed.deleted_count)

    print('\n=== 修复后（MongoDB 宽表，前 3 条）===')
    for d in mg.employee_wide.find({}, {'emp_no': 1, 'name': 1, 'dept_name': 1, '_id': 0}).limit(3):
        print('  ', d)
    print('\n已同步 %d 条宽表文档，并重算 %d 个部门统计' % (n, len(FIX)))


if __name__ == '__main__':
    main()
