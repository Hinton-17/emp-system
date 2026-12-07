# -*- coding: utf-8 -*-
"""员工信息管理系统 —— 命令行演示入口（答辩演示用）。

运行：python app.py
菜单里同时覆盖 F1~F7，演示时按题目顺序点一遍即可。
注意：新增/修改/删除只是写 MySQL + Outbox，
要看到 MongoDB 里的变化，先执行菜单 9（同步）。
"""
import json
from repository import (create_employee, update_employee, set_status,
                        list_departments, ConflictError)
from query import (list_employees, get_employee, dept_stats_report, print_table)
from outbox_worker import process_batch
from reconcile import reconcile
from db import mysql_conn


def choose_dept():
    depts = list_departments()
    for d in depts:
        print('  %d: %s' % (d['dept_id'], d['dept_name']))
    while True:
        try:
            did = int(input('  输入部门编号: ').strip())
            if any(d['dept_id'] == did for d in depts):
                return did
        except ValueError:
            pass
        print('  无效，请重输')


def current_version(emp_no):
    """修改/删除前先拿到当前版本（模拟读库带下来的 version）。"""
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT version FROM employee WHERE emp_no=%s', (emp_no,))
            r = cur.fetchone()
            return r['version'] if r else None
    finally:
        conn.close()


def sync_now():
    ok, fail, delays = process_batch(verbose=True)
    print('同步完成: 成功 %d / 失败 %d' % (ok, fail))


def m_add():
    print('\n--- F3 新增员工 ---')
    name = input('姓名: ').strip()
    did = choose_dept()
    salary = float(input('薪资: ').strip())
    hire = input('入职日期(YYYY-MM-DD): ').strip()
    skills = input('技能(逗号分隔，可留空): ').strip()
    profile = {'skills': [s.strip() for s in skills.split(',') if s.strip()]}
    try:
        emp_no = create_employee({'name': name, 'dept_id': did, 'salary': salary,
                                  'hire_date': hire, 'profile': profile})
        print('✅ 新增成功，工号 = %s（由 MySQL emp_seq 行锁生成）' % emp_no)
        print('   下一步执行菜单 9 同步到 MongoDB')
    except ValueError as e:
        print('❌ 校验失败: %s' % e)


def m_update():
    print('\n--- F4 修改员工 ---')
    emp_no = input('工号: ').strip()
    v = current_version(emp_no)
    if v is None:
        print('员工不存在: %s' % emp_no)
        return
    print('当前版本 v%s' % v)
    data = {}
    if input('改姓名? (y/N): ').strip().lower() == 'y':
        data['name'] = input('新姓名: ').strip()
    if input('改部门? (y/N): ').strip().lower() == 'y':
        data['dept_id'] = choose_dept()
    if input('改薪资? (y/N): ').strip().lower() == 'y':
        data['salary'] = float(input('新薪资: ').strip())
    if not data:
        print('没有要修改的内容')
        return
    try:
        snap = update_employee(emp_no, data, v)
        print('✅ 修改成功，版本 -> v%s' % snap['version'])
        if 'salary' in data:
            print('   薪资变动已写入 salary_log（旧值留痕）')
    except ConflictError as e:
        print('⚠️ %s' % e)


def m_status():
    print('\n--- F5 软删除 / 恢复 ---')
    emp_no = input('工号: ').strip()
    v = current_version(emp_no)
    if v is None:
        print('员工不存在')
        return
    op = input('删除输入 d，恢复输入 r: ').strip().lower()
    if op not in ('d', 'r'):
        print('无效输入')
        return
    try:
        set_status(emp_no, 0 if op == 'd' else 1, v)
        print('✅ 已%s（软删除不改物理行，只改 status）' % ('删除' if op == 'd' else '恢复'))
    except ConflictError as e:
        print('⚠️ %s' % e)


def m_list():
    print('\n--- F1 员工列表（读 MongoDB）---')
    page = int(input('页码(默认1): ').strip() or 1)
    size = int(input('每页(默认10): ').strip() or 10)
    dept = input('部门名筛选(回车=全部): ').strip()
    sort = input('排序字段(emp_no/salary/hire_date/name，回车=emp_no): ').strip() or 'emp_no'
    res = list_employees(page, size, dept_name=dept or None, sort_by=sort)
    print('共 %d 条，第 %d/%d 页' % (res['total'], res['page'], res['pages']))
    print_table(res['items'], ['emp_no', 'name', 'dept_name', 'salary', 'hire_date', 'status', 'version'])


def m_detail():
    print('\n--- F2 员工详情（读 MongoDB 宽表）---')
    emp_no = input('工号: ').strip()
    doc = get_employee(emp_no)
    if not doc:
        print('MongoDB 里没有该员工，先执行菜单 9 同步')
        return
    for k, v in doc.items():
        print('  %-14s %s' % (k, json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v))


def m_stats():
    print('\n--- F6 部门统计（读 dept_stats）---')
    rows = dept_stats_report()
    print_table(rows, ['dept_name', 'emp_count', 'active_count', 'avg_salary', 'max_salary', 'min_salary'])


def main():
    menu = '''
==================================================
  员工信息管理系统  |  MySQL 权威 + MongoDB 派生
==================================================
  1  新增员工            (F3)
  2  修改员工            (F4)
  3  删除/恢复           (F5)
  4  员工列表            (F1)
  5  员工详情            (F2)
  6  部门统计            (F6)
  7  两库对账            (F7)
  8  查看 Outbox 待投事件数
  9  立即同步 Outbox -> MongoDB
  0  退出
--------------------------------------------------'''
    while True:
        print(menu)
        c = input('请选择: ').strip()
        try:
            if c == '1': m_add()
            elif c == '2': m_update()
            elif c == '3': m_status()
            elif c == '4': m_list()
            elif c == '5': m_detail()
            elif c == '6': m_stats()
            elif c == '7': reconcile()
            elif c == '8':
                conn = mysql_conn()
                with conn.cursor() as cur:
                    cur.execute('SELECT status, COUNT(*) c FROM outbox_event GROUP BY status')
                    for r in cur.fetchall():
                        print('  status=%s : %d 条' % (r['status'], r['c']))
                conn.close()
            elif c == '9': sync_now()
            elif c == '0':
                print('再见')
                break
            else:
                print('无效选择')
        except Exception as e:
            print('出错: %s' % e)
        input('\n按回车继续...')


if __name__ == '__main__':
    main()
