from flask import Flask, render_template_string, request, redirect, url_for, jsonify, send_from_directory
import os
import json
from quick_eval import run_eval, load_cases

# 全局绝对路径定义
BASE_PATH = os.path.abspath(".")
ABS_DATASETS = os.path.join(BASE_PATH, "datasets")
ABS_REPORTS = os.path.join(BASE_PATH, "reports")

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False

os.makedirs(ABS_DATASETS, exist_ok=True)
os.makedirs(ABS_REPORTS, exist_ok=True)

# 全局内联样式，无需外部CDN
GLOBAL_CSS = """
*{box-sizing:border-box;font-family:Microsoft YaHei, sans-serif;margin:0;padding:0}
.navbar{background:#0d6efd;color:white;padding:12px 20px;display:flex;align-items:center;gap:30px}
.navbar a{color:white;text-decoration:none;font-size:18px}
.navbar-brand{font-size:24px;font-weight:bold}
.container{max-width:1300px;margin:20px auto;padding:0 20px}
.d-flex{display:flex}
.j-between{justify-content:space-between;align-items:center}
.mb4{margin-bottom:24px}
.card{border:1px solid #eee;border-radius:8px;padding:16px;box-shadow:0 1px 3px #eee}
table{width:100%;border-collapse:collapse;margin:10px 0}
th,td{border-bottom:1px solid #eee;padding:10px;text-align:left}
th{background:#f8f9fa}
.btn{padding:6px 14px;border:none;border-radius:4px;cursor:pointer;font-size:14px}
.btn-primary{background:#0d6efd;color:white}
.btn-danger{background:#dc3545;color:white}
.modal-mask{position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.4);display:none;align-items:center;justify-content:center}
.modal-box{background:white;width:500px;padding:20px;border-radius:8px}
.form-control{width:100%;padding:8px;border:1px solid #ccc;border-radius:4px;margin:6px 0}
.d-none{display:none !important}
.row{display:flex;gap:16px;margin:12px 0}
.col-3{flex:1}
.alert-info{background:#cfe2ff;padding:10px;border-radius:4px;margin:10px 0}
.alert-success{background:#d1e7dd;padding:10px;border-radius:4px;margin:10px 0}
.progress{width:100%;height:10px;background:#eee;border-radius:5px}
.progress-bar{height:100%;background:#0d6efd;transition:0.3s}
.fs-3{font-size:28px;font-weight:bold;margin:8px 0}
h2{margin:10px 0 20px}
"""

# 页面1：用例管理【新增搜索框+前端过滤JS】
PAGE_CASES = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>用例管理</title>
<style>""" + GLOBAL_CSS + """</style>
</head>
<body>
<nav class="navbar">
    <a class="navbar-brand" href="/">智能体自动化评测平台</a>
    <div>
        <a href="/cases">用例管理</a>
        <a href="/eval">提交评测</a>
        <a href="/reports">报告列表</a>
    </div>
</nav>
<div class="container">
    <div class="d-flex j-between mb4">
        <h2>评测用例管理</h2>
        <button class="btn btn-primary" onclick="openModal()">添加用例</button>
    </div>
    <!-- 搜索区域 -->
    <div class="card mb4" style="display:flex;gap:12px;align-items:center;padding:12px">
        <label>搜索：</label>
        <input class="form-control" id="searchInput" placeholder="输入场景 / 用户问题 模糊匹配" style="width:400px;">
        <button class="btn btn-primary" onclick="filterTable()">搜索</button>
        <button class="btn" onclick="resetFilter()">重置</button>
    </div>
    <div class="card">
        <table id="caseTable">
            <thead>
                <tr>
                    <th>用例ID</th>
                    <th>场景</th>
                    <th>用户问题</th>
                    <th>必含关键词</th>
                    <th>违禁词</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>
                {% for item in cases %}
                <tr>
                    <td>{{item.task_id}}</td>
                    <td>{{item.scene}}</td>
                    <td>{{item.query}}</td>
                    <td>{{item.must_mention|join(',')}}</td>
                    <td>{{item.forbidden|join(',')}}</td>
                    <td><button class="btn btn-danger del" onclick="delCase('{{item.task_id}}')">删除</button></td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</div>
<!-- 弹窗 -->
<div class="modal-mask" id="mask" onclick="closeMask(event)">
    <div class="modal-box" onclick="event.stopPropagation()">
        <h5>新增用例</h5>
        <label>场景</label>
        <input class="form-control" id="scene">
        <label>用户问题</label>
        <textarea class="form-control" id="query"></textarea>
        <label>必含关键词(逗号分隔)</label>
        <input class="form-control" id="must">
        <label>违禁词(逗号分隔)</label>
        <input class="form-control" id="forbid" value="不知道,不清楚">
        <div style="margin-top:12px;gap:10px;display:flex">
            <button class="btn" onclick="closeModal()">取消</button>
            <button class="btn btn-primary" onclick="saveCase()">保存</button>
        </div>
    </div>
</div>
<script>
const mask = document.getElementById('mask')
function openModal(){mask.style.display='flex'}
function closeModal(){mask.style.display='none'}
function closeMask(e){if(e.target===mask) mask.style.display='none'}

// 搜索过滤表格
function filterTable(){
    const keyword = document.getElementById("searchInput").value.trim().toLowerCase();
    const table = document.getElementById("caseTable");
    const trList = table.querySelectorAll("tbody tr");
    trList.forEach(tr=>{
        const sceneText = tr.children[1].innerText.toLowerCase();
        const qText = tr.children[2].innerText.toLowerCase();
        if(sceneText.includes(keyword) || qText.includes(keyword)){
            tr.style.display = "";
        }else{
            tr.style.display = "none";
        }
    })
}
// 重置清空搜索
function resetFilter(){
    document.getElementById("searchInput").value = "";
    const trList = document.querySelectorAll("#caseTable tbody tr");
    trList.forEach(tr=>tr.style.display = "");
}
// 回车快捷搜索
document.getElementById("searchInput").addEventListener("keydown",function(e){
    if(e.key === "Enter") filterTable();
})

async function saveCase(){
    const data = {
        scene: document.getElementById('scene').value,
        query: document.getElementById('query').value,
        must_mention: document.getElementById('must').value,
        forbidden: document.getElementById('forbid').value
    }
    const res = await fetch('/cases/add',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify(data)
    })
    if(res.ok) location.reload()
}
async function delCase(tid){
    if(!confirm('确认删除？')) return
    const res = await fetch('/cases/delete/'+tid,{method:'POST'})
    if(res.ok) location.reload()
}
</script>
</body>
</html>
"""

# 页面2：提交评测（原生fetch，无外部JS）
PAGE_EVAL = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>提交评测</title>
<style>""" + GLOBAL_CSS + """</style>
</head>
<body>
<nav class="navbar">
    <a class="navbar-brand" href="/">智能体自动化评测平台</a>
    <div>
        <a href="/cases">用例管理</a>
        <a href="/eval">提交评测</a>
        <a href="/reports">报告列表</a>
    </div>
</nav>
<div class="container">
    <h2>提交评测任务</h2>
    <div class="card">
        <p>当前用例集：service_cases.jsonl</p>
        <p>用例总数：<span id="cnt">{{count}}</span></p>
        <button class="btn btn-primary" style="margin:12px 0;font-size:18px;padding:10px 24px" id="runBtn">开始评测</button>
        <div id="loading" class="d-none">
            <div class="alert-info">评测运行中，请等待...</div>
            <div class="progress">
                <div class="progress-bar" id="bar"></div>
            </div>
        </div>
        <div id="resultBox" class="d-none">
            <div class="alert-success">评测完成</div>
            <div class="row">
                <div class="col-3"><div class="card" style="text-align:center"><h5>总用例</h5><p class="fs-3" id="rtotal"></p></div></div>
                <div class="col-3"><div class="card" style="text-align:center"><h5>通过</h5><p class="fs-3" id="rpass"></p></div></div>
                <div class="col-3"><div class="card" style="text-align:center"><h5>通过率</h5><p class="fs-3" id="rrate"></p></div></div>
                <div class="col-3"><div class="card" style="text-align:center"><h5>平均分</h5><p class="fs-3" id="ravg"></p></div></div>
            </div>
            <a href="/reports"><button class="btn btn-primary" style="margin-top:12px">查看全部报告</button></a>
        </div>
    </div>
</div>
<script>
const btn = document.getElementById('runBtn');
btn.onclick = async ()=>{
    btn.disabled = true;
    document.getElementById('loading').classList.remove('d-none');
    document.getElementById('resultBox').classList.add('d-none');
    let p = 0;
    const timer = setInterval(()=>{
        p = Math.min(p+6,90);
        document.getElementById('bar').style.width = p+'%';
    },400)
    const res = await fetch('/eval/run',{method:'POST'})
    clearInterval(timer);
    document.getElementById('bar').style.width = '100%';
    const data = await res.json()
    document.getElementById('loading').classList.add('d-none');
    document.getElementById('resultBox').classList.remove('d-none');
    const d = data.result.summary;
    document.getElementById('rtotal').innerText = d.total;
    document.getElementById('rpass').innerText = d.passed;
    document.getElementById('rrate').innerText = d.pass_rate_display;
    document.getElementById('ravg').innerText = d.avg_score_display;
    btn.disabled = false;
}
</script>
</body>
</html>
"""

# 页面3：报告列表【链接改为兜底read_report接口，文件名前缀修正】
PAGE_REPORTS = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>报告列表</title>
<style>""" + GLOBAL_CSS + """</style>
</head>
<body>
<nav class="navbar">
    <a class="navbar-brand" href="/">智能体自动化评测平台</a>
    <div>
        <a href="/cases">用例管理</a>
        <a href="/eval">提交评测</a>
        <a href="/reports">报告列表</a>
    </div>
</nav>
<div class="container">
    <h2>历史评测报告</h2>
    <div class="card">
        <table>
            <thead>
                <tr>
                    <th>生成时间</th>
                    <th>总用例</th>
                    <th>通过率</th>
                    <th>平均分</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>
                {% for r in reports %}
                {% set html_file = r.filename.replace("eval_result_", "eval_report_").replace(".json", ".html") %}
                <tr>
                    <td>{{r.timestamp}}</td>
                    <td>{{r.total}}</td>
                    <td>{{r.pass_rate}}</td>
                    <td>{{r.avg_score}}</td>
                    <td><a href="/read_report/{{html_file}}" target="_blank"><button class="btn btn-primary btn-sm">查看报告</button></a></td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>
</div>
</body>
</html>
"""

# 路由
@app.route('/')
def index():
    return redirect(url_for('case_page'))

@app.route('/cases')
def case_page():
    case_list = load_cases(os.path.join(ABS_DATASETS, "service_cases.jsonl"))
    return render_template_string(PAGE_CASES, cases=case_list)

@app.route('/cases/add', methods=["POST"])
def case_add():
    data = request.json
    file_path = os.path.join(ABS_DATASETS, "service_cases.jsonl")
    all_case = load_cases(file_path)
    new_id = f"case_{len(all_case)+1:03d}"
    item = {
        "task_id": new_id,
        "scene": data["scene"].strip(),
        "query": data["query"].strip(),
        "must_mention": [x.strip() for x in data["must_mention"].split(",") if x.strip()],
        "forbidden": [x.strip() for x in data["forbidden"].split(",") if x.strip()]
    }
    json_line = json.dumps(item, ensure_ascii=False)
    with open(file_path, "a", encoding="utf-8") as f:
        if os.path.getsize(file_path) > 0:
            f.write("\n")
        f.write(json_line)
    return jsonify({"ok":1})

@app.route('/cases/delete/<tid>', methods=["POST"])
def case_del(tid):
    all_case = load_cases(os.path.join(ABS_DATASETS, "service_cases.jsonl"))
    all_case = [x for x in all_case if x["task_id"] != tid]
    with open(os.path.join(ABS_DATASETS, "service_cases.jsonl"), "w", encoding="utf-8") as f:
        for c in all_case:
            f.write(json.dumps(c, ensure_ascii=False)+"\n")
    return jsonify({"ok":1})

@app.route('/eval')
def eval_page():
    cnt = len(load_cases(os.path.join(ABS_DATASETS, "service_cases.jsonl")))
    return render_template_string(PAGE_EVAL, count=cnt)

@app.route('/eval/run', methods=["POST"])
def eval_run():
    case_list = load_cases(os.path.join(ABS_DATASETS, "service_cases.jsonl"))
    res_data = run_eval(case_list)
    return jsonify({"success":True, "result":res_data})

@app.route('/reports')
def report_page():
    files = []
    for fname in os.listdir(ABS_REPORTS):
        if fname.startswith("eval_result_") and fname.endswith(".json"):
            try:
                with open(os.path.join(ABS_REPORTS, fname), "r", encoding="utf-8") as f:
                    d = json.load(f)
                files.append({
                    "filename": fname,
                    "timestamp": d["timestamp"],
                    "total": d["summary"]["total"],
                    "pass_rate": d["summary"]["pass_rate_display"],
                    "avg_score": d["summary"]["avg_score_display"]
                })
            except Exception as e:
                continue
    files.sort(key=lambda x:x["timestamp"], reverse=True)
    return render_template_string(PAGE_REPORTS, reports=files)

# 兜底读取报表接口（直接读取html文本返回，彻底避开send_from_directory Windows兼容问题）
@app.route('/read_report/<html_name>')
def read_report(html_name):
    full_path = os.path.join(ABS_REPORTS, html_name)
    if not os.path.exists(full_path):
        return "报告文件不存在，请重新运行评测生成",404
    with open(full_path,"r",encoding="utf-8") as f:
        html_content = f.read()
    return html_content

# 静态资源路由（绝对路径）
@app.route('/reports/<path:fname>')
def static_report(fname):
    full_file = os.path.join(ABS_REPORTS, fname)
    if not os.path.exists(full_file):
        return "文件不存在", 404
    return send_from_directory(ABS_REPORTS, fname)

if __name__ == '__main__':
    app.run(debug=True, port=5000)