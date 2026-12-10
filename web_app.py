# -*- coding: utf-8 -*-
"""员工信息管理系统 —— Flask Web 版（答辩浏览器演示入口）。

与命令行版 app.py 共用同一套 repository / query / reconcile / outbox_worker，
严格遵守架构约束：
- A1/A2 写操作只落 MySQL + 同事务 Outbox 事件（repository.py 负责）
- A3 页面只读 MongoDB 派生库；要看到写后的变化需执行一次同步（下方 /sync 按钮或命令行 Worker）
- A4 工号由 MySQL emp_seq 行锁生成

运行： python web_app.py
打开： http://127.0.0.1:5000
"""
import json
from types import SimpleNamespace
from flask import (Flask, request, render_template_string, redirect,
                   url_for, flash, jsonify)

from repository import (create_employee, update_employee, set_status,
                        list_departments, ConflictError)
from query import list_employees, get_employee, dept_stats_report, SORTABLE
from reconcile import reconcile
from outbox_worker import process_batch
from db import mysql_conn

app = Flask(__name__)
app.secret_key = 'emp-system-demo'


# ---------- 辅助：从 MySQL 权威库读薪资流水 / 从 Mongo 读审计日志 ----------
def salary_logs(emp_no):
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT old_salary, new_salary, change_time, operator
                FROM salary_log WHERE emp_no=%s ORDER BY change_time DESC
            """, (emp_no,))
            return cur.fetchall()
    finally:
        conn.close()


def op_logs(emp_no=None, limit=20):
    from db import mongo_db
    flt = {'emp_no': emp_no} if emp_no else {}
    return list(mongo_db().op_log.find(flt, {'_id': 0}).sort('ts', -1).limit(limit))


def pending_count():
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) n FROM outbox_event WHERE status=0")
            return cur.fetchone()['n']
    finally:
        conn.close()


# ---------- 公共布局 ----------
BASE = """
<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{% block title %}员工信息管理系统{% endblock %}</title>
<style>
:root{--navy:#0f2c4c;--blue:#1b6ec2;--gold:#c9a227;--bg:#f4f6fa;--card:#fff;--line:#e3e8ef;--ink:#1f2d3d;--muted:#6b7a8d;--green:#1a9c6b;--red:#d64545}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:"Microsoft YaHei","PingFang SC",sans-serif;background:var(--bg);color:var(--ink);font-size:14px;line-height:1.55}
header{background:linear-gradient(120deg,var(--navy),#1b4f7c);color:#fff;padding:0 28px;display:flex;align-items:center;justify-content:space-between;height:64px;box-shadow:0 2px 10px rgba(15,44,76,.25)}
header .brand{font-size:19px;font-weight:700;letter-spacing:.5px}
header .brand small{font-weight:400;font-size:12px;opacity:.75;margin-left:10px}
nav a{color:#dce8f5;text-decoration:none;margin-left:20px;font-size:14px;padding:6px 10px;border-radius:6px}
nav a:hover,nav a.active{background:rgba(255,255,255,.15);color:#fff}
.wrap{max-width:1180px;margin:24px auto;padding:0 20px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin-bottom:22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;box-shadow:0 2px 8px rgba(20,40,70,.05)}
.card .k{color:var(--muted);font-size:12px}
.card .v{font-size:26px;font-weight:700;color:var(--navy);margin-top:4px}
.card .v.gold{color:var(--gold)}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px;box-shadow:0 2px 8px rgba(20,40,70,.05)}
.panel h2{font-size:17px;margin-bottom:16px;color:var(--navy);border-left:4px solid var(--gold);padding-left:10px}
table{width:100%;border-collapse:collapse}
th,td{padding:10px 12px;text-align:left;border-bottom:1px solid var(--line)}
th{background:#f7f9fc;color:var(--navy);font-weight:600;white-space:nowrap}
tr:hover td{background:#fafcff}
.tag{display:inline-block;padding:2px 9px;border-radius:12px;font-size:12px}
.tag.on{background:#e6f7ef;color:var(--green)}
.tag.off{background:#fdeaea;color:var(--red)}
.tag.gold{background:#fbf3d6;color:#8a6d00}
.btn{display:inline-block;background:var(--blue);color:#fff;border:none;padding:8px 15px;border-radius:7px;text-decoration:none;cursor:pointer;font-size:13px}
.btn:hover{background:#155a9e}
.btn.ghost{background:#eef3f9;color:var(--navy)}
.btn.gold{background:var(--gold);color:#3a2e00}
.btn.danger{background:var(--red)}
.btn.sm{padding:4px 10px;font-size:12px}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin-bottom:18px}
.bar label{font-size:12px;color:var(--muted);display:block;margin-bottom:4px}
.bar input,.bar select{padding:8px 10px;border:1px solid var(--line);border-radius:7px;font-size:13px;min-width:150px}
.bar .btn{align-self:end}
.pager{margin-top:16px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.pager a{padding:5px 11px;border:1px solid var(--line);border-radius:6px;text-decoration:none;color:var(--navy)}
.pager a.cur{background:var(--navy);color:#fff;border-color:var(--navy)}
.alert{padding:12px 16px;border-radius:8px;margin-bottom:16px}
.alert.ok{background:#e6f7ef;color:#0e6e4a}
.alert.err{background:#fdeaea;color:#a32020}
.form-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}
.form-grid label{font-size:13px;color:var(--muted);display:block;margin-bottom:4px}
.form-grid input,.form-grid select{width:100%;padding:9px 11px;border:1px solid var(--line);border-radius:7px;font-size:14px}
.form-grid .full{grid-column:1/-1}
.kv{display:grid;grid-template-columns:repeat(2,1fr);gap:12px 26px}
.kv .item{border-bottom:1px dashed var(--line);padding:6px 0}
.kv .item b{color:var(--muted);font-weight:400;display:block;font-size:12px}
.chips span{display:inline-block;background:#eef3f9;color:var(--navy);padding:3px 10px;border-radius:12px;margin:2px 4px 2px 0;font-size:12px}
.footer{text-align:center;color:var(--muted);font-size:12px;padding:26px}
h3.sec{font-size:15px;color:var(--navy);margin:22px 0 10px}
</style></head><body>
<header>
  <div class="brand">🏢 员工信息管理系统 <small>Polyglot Persistence · MySQL + MongoDB</small></div>
  <nav>
    <a href="{{ url_for('index') }}" class="{{ 'active' if active=='list' else '' }}">员工列表</a>
    <a href="{{ url_for('stats') }}" class="{{ 'active' if active=='stats' else '' }}">部门统计</a>
    <a href="{{ url_for('reconcile_page') }}" class="{{ 'active' if active=='recon' else '' }}">两库对账</a>
    <a href="{{ url_for('audit') }}" class="{{ 'active' if active=='audit' else '' }}">审计日志</a>
  </nav>
</header>
<div style="background:#fff8e1;border-bottom:1px solid #f0e2b6;padding:8px 28px;text-align:right">
  <span style="color:#8a6d00;font-size:12px;margin-right:12px">写操作先落 MySQL，点同步投影到 MongoDB（Outbox 最终一致）</span>
  <form method="post" action="{{ url_for('sync') }}" style="display:inline">
    <button class="btn gold sm" type="submit">⟳ 立即同步{% if pending %}（{{ pending }}）{% endif %}</button>
  </form>
</div>
<div class="wrap">
{% with msgs = get_flashed_messages(with_categories=true) %}
  {% for cat,msg in msgs %}<div class="alert {{ 'ok' if cat=='ok' else 'err' }}">{{ msg }}</div>{% endfor %}
{% endwith %}
{% block content %}{% endblock %}
</div>
<div class="footer">NoSQL 课程设计 · 项目二 · 权威写库 MySQL / 派生读库 MongoDB / Outbox 最终一致</div>
</body></html>
"""


@app.context_processor
def inject_pending():
    return {'pending': pending_count()}


# ---------- F1 员工列表 ----------
LIST_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="cards">
  <div class="card"><div class="k">在册员工总数</div><div class="v">{{ result.total if result else 0 }}</div></div>
  <div class="card"><div class="k">当前页</div><div class="v">{{ result.page if result else 1 }}</div></div>
  <div class="card"><div class="k">待同步事件（Outbox）</div><div class="v gold">{{ pending }}</div></div>
  <div class="card"><div class="k">架构</div><div class="v" style="font-size:15px;margin-top:10px">MySQL → Outbox → MongoDB</div></div>
</div>
<div class="panel">
  <h2>F1　员工列表　<span style="font-size:12px;color:var(--muted);font-weight:400">（读 MongoDB 派生宽表）</span></h2>
  <form class="bar" method="get" action="{{ url_for('index') }}">
    <div><label>姓名关键字</label><input name="keyword" value="{{ q.keyword }}" placeholder="模糊匹配"></div>
    <div><label>部门</label><select name="dept_name"><option value="">全部</option>
      {% for d in depts %}<option value="{{ d.dept_name }}" {{ 'selected' if d.dept_name==q.dept_name else '' }}>{{ d.dept_name }}</option>{% endfor %}
    </select></div>
    <div><label>入职日期 ≥</label><input type="date" name="hire_from" value="{{ q.hire_from }}"></div>
    <div><label>排序字段</label><select name="sort_by">
      {% for s in ['emp_no','name','salary','hire_date','version'] %}<option value="{{ s }}" {{ 'selected' if s==q.sort_by else '' }}>{{ s }}</option>{% endfor %}
    </select></div>
    <div><label>方向</label><select name="sort_dir"><option value="1" {{ 'selected' if q.sort_dir==1 else '' }}>升序</option><option value="-1" {{ 'selected' if q.sort_dir==-1 else '' }}>降序</option></select></div>
    <button class="btn" type="submit">查询</button>
    <a class="btn ghost" href="{{ url_for('index') }}">重置</a>
    <a class="btn gold" href="{{ url_for('add') }}">＋ 新增员工</a>
  </form>
  {% if result %}
  <table>
    <thead><tr><th>工号</th><th>姓名</th><th>部门</th><th>薪资</th><th>入职日期</th><th>状态</th><th>版本</th><th>操作</th></tr></thead>
    <tbody>
    {% for e in result.items %}
      <tr>
        <td><a href="{{ url_for('detail', emp_no=e.emp_no) }}" style="color:var(--blue);text-decoration:none">{{ e.emp_no }}</a></td>
        <td>{{ e.name }}</td><td>{{ e.dept_name }}</td><td>¥ {{ '%.2f'|format(e.salary) }}</td><td>{{ e.hire_date }}</td>
        <td>{% if e.status==1 %}<span class="tag on">在职</span>{% else %}<span class="tag off">离职</span>{% endif %}</td>
        <td>v{{ e.version }}</td>
        <td><a class="btn sm ghost" href="{{ url_for('detail', emp_no=e.emp_no) }}">详情</a>
            <a class="btn sm" href="{{ url_for('edit', emp_no=e.emp_no) }}">修改</a></td>
      </tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="pager">
    {% if result.page>1 %}<a href="{{ page_urls[result.page-1] }}">‹ 上一页</a>{% endif %}
    {% for p in range(1, result.pages+1) %}
      <a href="{{ page_urls[p] }}" class="{{ 'cur' if p==result.page else '' }}">{{ p }}</a>
    {% endfor %}
    {% if result.page<result.pages %}<a href="{{ page_urls[result.page+1] }}">下一页 ›</a>{% endif %}
    <span style="color:var(--muted)">共 {{ result.total }} 条 / {{ result.pages }} 页</span>
  </div>
  {% else %}<p style="color:var(--muted)">暂无数据，请先执行同步。</p>{% endif %}
</div>
{% endblock %}
""")


@app.route('/')
def index():
    q = {
        'keyword': request.args.get('keyword', ''),
        'dept_name': request.args.get('dept_name', ''),
        'hire_from': request.args.get('hire_from', ''),
        'sort_by': request.args.get('sort_by', 'emp_no'),
        'sort_dir': int(request.args.get('sort_dir', 1)),
    }
    if q['sort_by'] not in SORTABLE:
        q['sort_by'] = 'emp_no'
    page = int(request.args.get('page', 1))
    result = list_employees(page=page, size=10, dept_name=q['dept_name'] or None,
                            hire_from=q['hire_from'] or None, sort_by=q['sort_by'],
                            sort_dir=q['sort_dir'], keyword=q['keyword'] or None)
    pager_args = {k: v for k, v in q.items() if v}
    # 预先算好每一页链接，避免 Jinja2 里混合 **kwargs 与普通参数的写法
    page_urls = {p: url_for('index', page=p, **pager_args) for p in range(1, result['pages'] + 1)}
    return render_template_string(LIST_TPL, result=SimpleNamespace(**result), q=q,
                                  depts=list_departments(), pager_args=pager_args,
                                  page_urls=page_urls, active='list')


# ---------- F2 员工详情 ----------
DETAIL_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="bar"><a class="btn ghost" href="{{ url_for('index') }}">‹ 返回列表</a></div>
<div class="panel">
  <h2>F2　员工详情　<span style="font-size:13px;color:var(--muted);font-weight:400">{{ e.emp_no }}　{{ e.name }}</span></h2>
  <div class="kv">
    <div class="item"><b>工号</b>{{ e.emp_no }}</div>
    <div class="item"><b>姓名</b>{{ e.name }}</div>
    <div class="item"><b>部门</b>{{ e.dept_name }}</div>
    <div class="item"><b>薪资</b>¥ {{ '%.2f'|format(e.salary) }}</div>
    <div class="item"><b>入职日期</b>{{ e.hire_date }}</div>
    <div class="item"><b>在职状态</b>{% if e.status==1 %}<span class="tag on">在职</span>{% else %}<span class="tag off">离职</span>{% endif %}</div>
    <div class="item"><b>版本号（乐观锁）</b>v{{ e.version }}</div>
    <div class="item"><b>最近同步时间</b>{{ e.synced_at }}</div>
  </div>
  <h3 class="sec">弹性档案 profile（技能 / 项目 / 证书）</h3>
  <div class="panel" style="background:#fafcff">
    {% for k,v in e.profile.items() %}
      <div style="margin-bottom:8px"><b style="color:var(--navy)">{{ {'skills':'技能','projects':'项目','certificates':'证书'}.get(k,k) }}</b>
      <div class="chips">{% if v %}{% for x in v %}<span>{{ x }}</span>{% endfor %}{% else %}<span style="color:var(--muted)">—</span>{% endif %}</div></div>
    {% else %}<p style="color:var(--muted)">无弹性档案</p>{% endfor %}
  </div>
  <div class="bar" style="margin-top:18px">
    <a class="btn" href="{{ url_for('edit', emp_no=e.emp_no) }}">修改员工</a>
    {% if e.status==1 %}
      <form method="post" action="{{ url_for('setstatus', emp_no=e.emp_no) }}" onsubmit="return confirm('确认办理离职（软删除）？')">
        <input type="hidden" name="status" value="0"><input type="hidden" name="version" value="{{ e.version }}">
        <button class="btn danger" type="submit">办理离职</button></form>
    {% else %}
      <form method="post" action="{{ url_for('setstatus', emp_no=e.emp_no) }}">
        <input type="hidden" name="status" value="1"><input type="hidden" name="version" value="{{ e.version }}">
        <button class="btn" type="submit">恢复在职</button></form>
    {% endif %}
  </div>
</div>
<div class="panel" style="margin-top:18px">
  <h2>薪资流水　<span style="font-size:12px;color:var(--muted);font-weight:400">（MySQL salary_log · 调薪旧值留痕）</span></h2>
  {% if sals %}<table><thead><tr><th>原薪资</th><th>新薪资</th><th>变更时间</th><th>操作人</th></tr></thead><tbody>
    {% for s in sals %}<tr><td>¥ {{ '%.2f'|format(s.old_salary) }}</td><td>¥ {{ '%.2f'|format(s.new_salary) }}</td><td>{{ s.change_time }}</td><td>{{ s.operator }}</td></tr>{% endfor %}
  </tbody></table>{% else %}<p style="color:var(--muted)">暂无调薪记录</p>{% endif %}
</div>
<div class="panel" style="margin-top:18px">
  <h2>审计日志　<span style="font-size:12px;color:var(--muted);font-weight:400">（MongoDB op_log · 每次同步投影留痕）</span></h2>
  {% if logs %}<table><thead><tr><th>时间</th><th>事件类型</th><th>部门</th><th>详情</th></tr></thead><tbody>
    {% for l in logs %}<tr><td>{{ l.ts }}</td><td><span class="tag gold">{{ l.event_type }}</span></td><td>{{ l.dept_name }}</td><td>{{ l.detail }}</td></tr>{% endfor %}
  </tbody></table>{% else %}<p style="color:var(--muted)">暂无审计记录</p>{% endif %}
</div>
{% endblock %}
""")


@app.route('/employee/<emp_no>')
def detail(emp_no):
    e = get_employee(emp_no)
    if not e:
        flash('MongoDB 里没有该员工，请先到首页执行“立即同步”', 'err')
        return redirect(url_for('index'))
    return render_template_string(DETAIL_TPL, e=e, sals=salary_logs(emp_no),
                                  logs=op_logs(emp_no), active='list')


# ---------- F3 新增 ----------
ADD_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="bar"><a class="btn ghost" href="{{ url_for('index') }}">‹ 返回列表</a></div>
<div class="panel" style="max-width:760px">
  <h2>F3　新增员工　<span style="font-size:12px;color:var(--muted);font-weight:400">（写 MySQL，工号由权威库生成）</span></h2>
  <form method="post" action="{{ url_for('add') }}">
    <div class="form-grid">
      <div><label>姓名 *</label><input name="name" required></div>
      <div><label>部门 *</label><select name="dept_id" required>{% for d in depts %}<option value="{{ d.dept_id }}">{{ d.dept_name }}</option>{% endfor %}</select></div>
      <div><label>薪资 *</label><input name="salary" type="number" step="0.01" required></div>
      <div><label>入职日期 *</label><input name="hire_date" type="date" required></div>
      <div class="full"><label>技能（逗号分隔）</label><input name="skills" placeholder="如：Python, MongoDB, Docker"></div>
      <div class="full"><label>项目（逗号分隔）</label><input name="projects" placeholder="如：员工门户, 考勤系统"></div>
      <div class="full"><label>证书（逗号分隔）</label><input name="certificates" placeholder="如：英语四级, 计算机二级"></div>
    </div>
    <div class="bar" style="margin-top:20px"><button class="btn" type="submit">提交新增</button>
      <span style="color:var(--muted);font-size:12px">提交后到首页点“立即同步”，MongoDB 列表即可看到</span></div>
  </form>
</div>
{% endblock %}
""")


@app.route('/add', methods=['GET', 'POST'])
def add():
    if request.method == 'POST':
        def parts(name):
            return [x.strip() for x in request.form.get(name, '').split(',') if x.strip()]
        profile = {'skills': parts('skills'), 'projects': parts('projects'),
                   'certificates': parts('certificates')}
        try:
            emp_no = create_employee({
                'name': request.form['name'].strip(),
                'dept_id': int(request.form['dept_id']),
                'salary': float(request.form['salary']),
                'hire_date': request.form['hire_date'],
                'profile': profile,
            }, operator='web')
            flash('新增成功，工号 = %s（MySQL 权威库生成）。请到首页点“立即同步”。' % emp_no, 'ok')
            return redirect(url_for('detail', emp_no=emp_no))
        except ValueError as ex:
            flash('校验失败：%s' % ex, 'err')
    return render_template_string(ADD_TPL, depts=list_departments(), active='list')


# ---------- F4 修改 ----------
EDIT_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="bar"><a class="btn ghost" href="{{ url_for('detail', emp_no=e.emp_no) }}">‹ 返回详情</a></div>
<div class="panel" style="max-width:760px">
  <h2>F4　修改员工　<span style="font-size:12px;color:var(--muted);font-weight:400">{{ e.emp_no }}　当前 v{{ e.version }}（乐观锁）</span></h2>
  <form method="post" action="{{ url_for('edit', emp_no=e.emp_no) }}">
    <input type="hidden" name="version" value="{{ e.version }}">
    <div class="form-grid">
      <div><label>姓名</label><input name="name" value="{{ e.name }}" required></div>
      <div><label>部门</label><select name="dept_id" required>{% for d in depts %}<option value="{{ d.dept_id }}" {{ 'selected' if d.dept_id==e.dept_id else '' }}>{{ d.dept_name }}</option>{% endfor %}</select></div>
      <div><label>薪资（改动会留流水）</label><input name="salary" type="number" step="0.01" value="{{ '%.2f'|format(e.salary) }}" required></div>
      <div><label>入职日期</label><input name="hire_date" type="date" value="{{ e.hire_date }}" required></div>
      <div class="full"><label>技能（逗号分隔）</label><input name="skills" value="{{ e.profile.skills|join(', ') if e.profile.skills else '' }}"></div>
      <div class="full"><label>项目（逗号分隔）</label><input name="projects" value="{{ e.profile.projects|join(', ') if e.profile.projects else '' }}"></div>
      <div class="full"><label>证书（逗号分隔）</label><input name="certificates" value="{{ e.profile.certificates|join(', ') if e.profile.certificates else '' }}"></div>
    </div>
    <div class="bar" style="margin-top:20px"><button class="btn" type="submit">保存修改</button>
      <span style="color:var(--muted);font-size:12px">并发修改会提示冲突，请刷新后重试</span></div>
  </form>
</div>
{% endblock %}
""")


@app.route('/employee/<emp_no>/edit', methods=['GET', 'POST'])
def edit(emp_no):
    # 修改页读 MySQL 权威库拿最新 version（乐观锁依据）
    conn = mysql_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("""SELECT e.emp_no,e.name,e.dept_id,e.salary,e.hire_date,e.version,e.profile
                           FROM employee e WHERE e.emp_no=%s""", (emp_no,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        flash('员工不存在', 'err')
        return redirect(url_for('index'))
    if request.method == 'POST':
        def parts(name):
            return [x.strip() for x in request.form.get(name, '').split(',') if x.strip()]
        profile = {'skills': parts('skills'), 'projects': parts('projects'),
                   'certificates': parts('certificates')}
        try:
            update_employee(emp_no, {
                'name': request.form['name'].strip(),
                'dept_id': int(request.form['dept_id']),
                'salary': float(request.form['salary']),
                'hire_date': request.form['hire_date'],
                'profile': profile,
            }, expect_version=int(request.form['version']), operator='web')
            flash('修改成功，已写入 MySQL；薪资变更已留流水。请到首页点“立即同步”。', 'ok')
            return redirect(url_for('detail', emp_no=emp_no))
        except ConflictError as ex:
            flash(str(ex), 'err')
        except ValueError as ex:
            flash('校验失败：%s' % ex, 'err')
    row['profile'] = json.loads(row['profile']) if isinstance(row['profile'], str) else (row['profile'] or {})
    return render_template_string(EDIT_TPL, e=row, depts=list_departments(), active='list')


# ---------- F5 删除 / 恢复 ----------
@app.route('/employee/<emp_no>/status', methods=['POST'])
def setstatus(emp_no):
    status = int(request.form['status'])
    version = int(request.form['version'])
    try:
        set_status(emp_no, status, version, operator='web')
        flash(('已办理离职（软删除）' if status == 0 else '已恢复在职') + '，请到首页点“立即同步”。', 'ok')
    except ConflictError as ex:
        flash(str(ex), 'err')
    return redirect(url_for('detail', emp_no=emp_no))


# ---------- F6 部门统计 ----------
STATS_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="panel">
  <h2>F6　部门统计　<span style="font-size:12px;color:var(--muted);font-weight:400">（读 MongoDB dept_stats 物化视图，秒开）</span></h2>
  <table><thead><tr><th>部门</th><th>总人数</th><th>在职人数</th><th>平均薪资</th><th>最高薪资</th><th>最低薪资</th><th>刷新时间</th></tr></thead><tbody>
  {% for s in rows %}<tr>
    <td><b>{{ s.dept_name }}</b></td><td>{{ s.emp_count }}</td><td>{{ s.active_count }}</td>
    <td>¥ {{ '%.2f'|format(s.avg_salary) }}</td><td>¥ {{ '%.2f'|format(s.max_salary) }}</td>
    <td>¥ {{ '%.2f'|format(s.min_salary) }}</td><td style="color:var(--muted)">{{ s.updated_at }}</td>
  </tr>{% endfor %}
  </tbody></table>
  <p style="color:var(--muted);font-size:12px;margin-top:12px">统计口径：薪资只算在职员工，避免离职人员拉低均值；由 Worker 投影后自动重算。</p>
</div>
{% endblock %}
""")


@app.route('/stats')
def stats():
    return render_template_string(STATS_TPL, rows=dept_stats_report(), active='stats')


# ---------- F7 两库对账 ----------
RECON_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="cards">
  <div class="card"><div class="k">MySQL 记录数</div><div class="v">{{ st.mysql_count }}</div></div>
  <div class="card"><div class="k">MongoDB 记录数</div><div class="v">{{ st.mongo_count }}</div></div>
  <div class="card"><div class="k">差异条数</div><div class="v {{ 'gold' if st.diff_count else '' }}">{{ st.diff_count }}</div></div>
  <div class="card"><div class="k">一致性</div><div class="v" style="font-size:18px;margin-top:10px;color:{{ 'var(--green)' if st.consistent else 'var(--red)' }}">{{ '✅ 一致' if st.consistent else '❌ 有差异' }}</div></div>
</div>
<div class="panel">
  <h2>F7　两库对账　<span style="font-size:12px;color:var(--muted);font-weight:400">（以 MySQL 权威库为准）</span></h2>
  {% if diffs %}<table><thead><tr><th>工号</th><th>差异类型</th><th>说明</th></tr></thead><tbody>
    {% for d in diffs %}<tr><td>{{ d.emp_no }}</td><td><span class="tag off">{{ d.kind }}</span></td><td>{{ d.detail }}</td></tr>{% endfor %}
  </tbody></table>{% else %}<div class="alert ok">✅ 两库一致，最终一致性达成（缺档 / 脏档 / 薪资差异 / 状态差异 均为 0）</div>{% endif %}
</div>
{% endblock %}
""")


@app.route('/reconcile')
def reconcile_page():
    diffs, st = reconcile(verbose=False)
    return render_template_string(RECON_TPL, diffs=diffs, st=st, active='recon')


# ---------- 审计日志（全局） ----------
AUDIT_TPL = BASE.replace('{% block content %}{% endblock %}', """
{% block content %}
<div class="panel">
  <h2>审计日志　<span style="font-size:12px;color:var(--muted);font-weight:400">（MongoDB op_log · 最近 20 条投影记录）</span></h2>
  {% if logs %}<table><thead><tr><th>时间</th><th>工号</th><th>事件类型</th><th>部门</th><th>详情</th></tr></thead><tbody>
    {% for l in logs %}<tr><td>{{ l.ts }}</td><td>{{ l.emp_no }}</td><td><span class="tag gold">{{ l.event_type }}</span></td><td>{{ l.dept_name }}</td><td>{{ l.detail }}</td></tr>{% endfor %}
  </tbody></table>{% else %}<p style="color:var(--muted)">暂无审计记录</p>{% endif %}
</div>
{% endblock %}
""")


@app.route('/audit')
def audit():
    return render_template_string(AUDIT_TPL, logs=op_logs(), active='audit')


# ---------- 立即同步（Outbox Worker 手动触发，对应 A2） ----------
@app.route('/sync', methods=['POST'])
def sync():
    ok, fail, delays = process_batch(verbose=False)
    if ok:
        msg = '同步完成：成功 %d 条，失败 %d 条。最终一致性已达成。' % (ok, fail)
    else:
        msg = '没有待同步事件（Outbox 队列为空）。'
    flash(msg, 'ok' if fail == 0 else 'err')
    return redirect(request.referrer or url_for('index'))


if __name__ == '__main__':
    print('=' * 56)
    print('员工信息管理系统 Web 版启动')
    print('打开浏览器访问: http://127.0.0.1:5000')
    print('=' * 56)
    app.run(host='127.0.0.1', port=5000, debug=False, threaded=True)
