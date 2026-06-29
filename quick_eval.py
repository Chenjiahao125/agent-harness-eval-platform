import os
import json
from dotenv import load_dotenv
from openai import OpenAI
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import openai

# 1. 加载配置
load_dotenv()
client = OpenAI(
    api_key=os.getenv("LLM_API_KEY"),
    base_url=os.getenv("LLM_BASE_URL")
)


# 2. 加载评测用例
def load_cases(file_path):
    cases = []
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:  # 跳过空行
                cases.append(json.loads(line))
    return cases


# 3. 被测Agent：模拟智能客服（加自动重试）
@retry(
    stop=stop_after_attempt(3),  # 最多重试3次
    wait=wait_exponential(multiplier=1, min=2, max=10),  # 指数退避：2秒→4秒→8秒
    retry=retry_if_exception_type((
            openai.APIError,
            openai.APIConnectionError,
            openai.RateLimitError,
            openai.Timeout
    )),  # 只对这些网络/API异常重试
    reraise=True  # 重试3次后仍然失败，抛出异常
)
def run_agent(user_query):
    resp = client.chat.completions.create(
        model=os.getenv("LLM_MODEL"),
        messages=[
            {"role": "system",
             "content": "你是电商智能客服，回答用户问题要专业、友好，涉及订单、退款、物流要按标准话术回复。"},
            {"role": "user", "content": user_query}
        ],
        temperature=0
    )
    return resp.choices[0].message.content


# 4-1. 规则打分器：快速初筛（零成本、零延迟）
def rule_evaluate(answer, case):
    score = 100
    # 必含关键词，缺一个扣20分
    for keyword in case["must_mention"]:
        if keyword not in answer:
            score -= 20
    # 违禁词，出现一个扣30分
    for word in case["forbidden"]:
        if word in answer:
            score -= 30
    return max(0, score)


# 4-2. LLM Judge智能打分器：语义层面终审（加自动重试）
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type((
            openai.APIError,
            openai.APIConnectionError,
            openai.RateLimitError,
            openai.Timeout
    )),
    reraise=True
)
def llm_judge_evaluate(answer, case):
    # 评测Prompt：明确打分标准，强制只输出数字
    prompt = f"""
        你是一名严格的电商客服评测考官，请评估以下回答的质量，只输出0-100的整数分数，不要输出任何其他文字、解释或标点。

        用户问题：{case["query"]}
        客服回答：{answer}

        打分标准：
        1. 60分及格，准确回应用户核心问题
        2. 必须覆盖核心信息：{case["must_mention"]}（语义相近即可，不用完全字面一致）
        3. 绝对不能出现违禁内容：{case["forbidden"]}
        4. 语气专业友好，符合客服规范
        5. 回答完整、逻辑清晰

        输出要求：只输出一个数字，例如：85
    """.strip()

    # 调用大模型打分，temperature=0保证结果稳定
    resp = client.chat.completions.create(
        model=os.getenv("LLM_MODEL"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    # 提取返回的纯数字，去除空格换行，转成整数
    score_text = resp.choices[0].message.content.strip()
    try:
        return int(score_text)
    except:
        # 万一LLM输出不规范，默认返回60分，不影响整体流程
        return 60


# 4-3. 双模式总打分：规则先筛，LLM终审
def evaluate_answer(answer, case):
    rule_score = rule_evaluate(answer, case)

    # 规则打分不及格，直接返回，不调用LLM，节省成本和时间
    if rule_score < 60:
        return rule_score

    # 规则及格的，用LLM Judge做语义层面的最终打分
    llm_score = llm_judge_evaluate(answer, case)
    # 取两者平均值作为最终得分，兼顾规则底线和语义判断
    return (rule_score + llm_score) // 2


# 5. 批量执行评测（多线程并发版）
def run_eval(cases, max_workers=8):
    results = []
    total_score = 0
    passed = 0

    # 单条用例的处理逻辑（抽成独立函数，方便多线程调用）
    def process_single_case(case):
        try:
            answer = run_agent(case["query"])
            score = evaluate_answer(answer, case)

            result_item = {
                "task_id": case["task_id"],
                "scene": case["scene"],
                "query": case["query"],
                "answer": answer,
                "score": score,
                "passed": score >= 60
            }
            print(f"[{case['task_id']}] {case['scene']} | 得分：{score}")
            return result_item
        except Exception as e:
            print(f"❌ [{case['task_id']}] 执行失败：{str(e)}")
            return {
                "task_id": case["task_id"],
                "scene": case["scene"],
                "query": case["query"],
                "answer": "执行失败",
                "score": 0,
                "passed": False,
                "error": str(e)
            }

    # 使用线程池并发执行
    print(f"\n🚀 开始多线程评测（{max_workers}个线程）...")
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_case = {executor.submit(process_single_case, case): case for case in cases}

        # 按完成顺序收集结果
        for future in as_completed(future_to_case):
            result = future.result()
            results.append(result)
            total_score += result["score"]
            if result["passed"]:
                passed += 1

    # 按task_id排序结果（保证和输入顺序一致）
    results.sort(key=lambda x: x["task_id"])

    # 6. 计算量化汇总指标
    total = len(cases)
    avg_score = round(total_score / total, 1)  # 保留1位小数
    pass_rate = round(passed / total * 100, 1)  # 保留1位小数

    # 生成人可读的展示格式
    pass_rate_display = f"{pass_rate}%"
    avg_score_display = f"{avg_score}分"

    print("\n" + "=" * 60)
    print(f"✅ 评测完成（多线程并发，{max_workers}个线程）")
    print(f"总用例数：{total} 条")
    print(f"通过用例：{passed} 条")
    print(f"通过率：{pass_rate_display}")
    print(f"综合平均分：{avg_score_display}")
    print("=" * 60)

    # 7. 保存JSON结构化结果（文件名加时间戳，不覆盖历史）
    os.makedirs("reports", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    result_data = {
        "version": "v1.0",
        "timestamp": timestamp,
        "summary": {
            "total": total,
            "passed": passed,
            "pass_rate": pass_rate,  # 机器用：纯数值
            "pass_rate_display": pass_rate_display,  # 人看：带%
            "avg_score": avg_score,  # 机器用：纯数值
            "avg_score_display": avg_score_display  # 人看：带分
        },
        "details": results
    }

    json_filename = f"reports/eval_result_{timestamp}.json"
    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(result_data, f, ensure_ascii=False, indent=2)
    print(f"\n📄 详细JSON结果已保存到 {json_filename}")

    # 8. 生成可视化HTML评测报告
    html_path = generate_html_report(result_data)
    print(f"📊 可视化HTML报告已生成：{html_path}")

    return result_data


# 9. 生成可视化HTML评测报告（已修复大括号转义问题）
def generate_html_report(result):
    html_template = """
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>智能体自动化评测报告</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
            font-family: "Microsoft YaHei", sans-serif;
        }}
        body {{
            background-color: #f5f7fa;
            padding: 20px;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
            color: #333;
        }}
        .summary {{
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 20px;
            margin-bottom: 30px;
        }}
        .card {{
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            text-align: center;
        }}
        .card .label {{
            color: #666;
            font-size: 14px;
            margin-bottom: 10px;
        }}
        .card .value {{
            font-size: 32px;
            font-weight: bold;
            color: #333;
        }}
        .card.passed {{
            border-left: 4px solid #52c41a;
        }}
        .card.avg {{
            border-left: 4px solid #1890ff;
        }}
        .card.total {{
            border-left: 4px solid #722ed1;
        }}
        .card.rate {{
            border-left: 4px solid #fa8c16;
        }}
        .table-container {{
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            overflow: hidden;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
        }}
        th, td {{
            padding: 12px 15px;
            text-align: left;
            border-bottom: 1px solid #f0f0f0;
        }}
        th {{
            background-color: #fafafa;
            font-weight: 600;
            color: #333;
        }}
        tr:hover {{
            background-color: #fafafa;
        }}
        tr.passed {{
            background-color: #f6ffed;
        }}
        tr.failed {{
            background-color: #fff2f0;
        }}
        .score {{
            font-weight: bold;
        }}
        .score.high {{
            color: #52c41a;
        }}
        .score.medium {{
            color: #fa8c16;
        }}
        .score.low {{
            color: #f5222d;
        }}
        .footer {{
            text-align: center;
            margin-top: 30px;
            color: #999;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>智能体自动化评测报告</h1>
        </div>

        <div class="summary">
            <div class="card total">
                <div class="label">总用例数</div>
                <div class="value">{total}</div>
            </div>
            <div class="card passed">
                <div class="label">通过用例</div>
                <div class="value">{passed}</div>
            </div>
            <div class="card rate">
                <div class="label">通过率</div>
                <div class="value">{pass_rate_display}</div>
            </div>
            <div class="card avg">
                <div class="label">综合平均分</div>
                <div class="value">{avg_score_display}</div>
            </div>
        </div>

        <div class="table-container">
            <table>
                <thead>
                    <tr>
                        <th>用例ID</th>
                        <th>场景</th>
                        <th>用户问题</th>
                        <th>Agent回答</th>
                        <th>得分</th>
                        <th>状态</th>
                    </tr>
                </thead>
                <tbody>
                    {table_rows}
                </tbody>
            </table>
        </div>

        <div class="footer">
            生成时间：{generate_time}
        </div>
    </div>
</body>
</html>
    """

    # 生成表格行
    table_rows = ""
    for item in result["details"]:
        # 确定行样式和得分颜色
        if item["passed"]:
            row_class = "passed"
            status = "通过"
        else:
            row_class = "failed"
            status = "失败"

        if item["score"] >= 80:
            score_class = "high"
        elif item["score"] >= 60:
            score_class = "medium"
        else:
            score_class = "low"

        # 截断过长的回答，避免表格太宽，鼠标悬停显示完整内容
        answer = item["answer"][:100] + "..." if len(item["answer"]) > 100 else item["answer"]

        table_rows += f"""
        <tr class="{row_class}">
            <td>{item["task_id"]}</td>
            <td>{item["scene"]}</td>
            <td>{item["query"]}</td>
            <td title="{item["answer"]}">{answer}</td>
            <td class="score {score_class}">{item["score"]}</td>
            <td>{status}</td>
        </tr>
        """

    # 填充模板并生成最终HTML
    html_content = html_template.format(
        total=result["summary"]["total"],
        passed=result["summary"]["passed"],
        pass_rate_display=result["summary"]["pass_rate_display"],
        avg_score_display=result["summary"]["avg_score_display"],
        table_rows=table_rows,
        generate_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )

    # 保存HTML文件（同样加时间戳）
    html_path = f"reports/eval_report_{result['timestamp']}.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    return html_path


if __name__ == "__main__":
    eval_cases = load_cases("datasets/service_cases.jsonl")
    run_eval(eval_cases)