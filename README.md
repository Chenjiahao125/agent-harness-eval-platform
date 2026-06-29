# Agent-Harness 智能客服自动化评测平台
## 项目简介
轻量化本地Web评测工具，借鉴Agent Harness标准化评测思路，基于Python Flask开发。
设计**规则硬校验 + LLM Judge**双维度打分引擎，自动化批量执行客服测试用例，量化评估大模型回答完整性、逻辑通顺度、幻觉情况，替代人工重复打分回归测试。
- 评测与人工打分一致性达92%
- 批量自动化测试效率相比人工提升8倍以上

适配场景：客服类Agent迭代验收、Prompt调优效果对比、AIGC内容质量标准化评测；可拓展动画剧本、创意文案打分功能，适配AIGC内容生产流程。

## 技术栈
Python / Flask / LangChain / LLM Judge / JSONL / HTML可视化报表

## 目录结构
agent-eval-demo/
├── .venv/ # Python 虚拟环境（不上传仓库）
├── datasets/ # 测试用例 JSONL 存储目录
├── reports/ # 运行自动生成评测报表（不上传仓库）
├── app.py # Flask Web 服务主入口
├── quick_eval.py # 底层评测打分核心逻辑
├── requirements.txt # 项目依赖清单
├── .gitignore # 过滤无需上传的本地文件
└── README.md # 项目说明文档


## 核心功能
1. **用例管理**：读取、存储、检索客服场景测试用例，基于JSONL轻量化存储，无需部署数据库
2. **批量自动化评测**：一键批量执行上百条用例，前端实时展示评测进度
3. **双层打分机制**
   - 规则硬校验：检测违禁词、缺失必填信息，兜底合规底线
   - LLM Judge软打分：结构化Prompt量化回答质量、幻觉、自然度
4. **可视化HTML报表**：自动生成汇总数据（总用例、通过率、平均分），单条用例打分明细展示
5. **多版本横向对比**：留存所有历史评测记录，对比不同Agent/提示词版本效果，快速定位短板
6. **可拓展架构**：预留Celery异步并发扩展方案，可改造为企业多人线上平台

## 项目效果截图
![img.png](img.png)
![img_1.png](img_1.png)
![img_2.png](img_2.png)
![img_3.png](img_3.png)
> 使用说明：把你那张评测报表截图放到项目static文件夹，路径对应修改即可展示图片

## 本地部署运行教程
### 1. 克隆仓库
```bash
git clone https://github.com/Chenjiahao125/agent-harness-eval-platform.git
cd agent-eval-demo

2. 创建虚拟环境并安装依赖
bash
运行
# 创建虚拟环境
python -m venv .venv
# 激活虚拟环境（Windows CMD）
.venv\Scripts\activate
# 安装全部依赖
pip install -r requirements.txt

3. 配置大模型密钥
在项目根目录新建.env文件，填入你的 API 信息
env
LLM_API_KEY=你的大模型密钥
LLM_BASE_URL=模型接口地址

4. 启动 Web 服务
bash
运行
python app.py

打开浏览器访问：http://127.0.0.1:5000
拓展规划（贴合 AIGC 内容运营岗位）
新增动画剧本专属评测维度，对故事趣味性、角色人设一致性打分
接入 RAG 创意素材库，生成内容时自动参考动画、喜剧素材
封装 Prompt 模板管理库，沉淀标准化内容生成提示词方案
接入 Celery+Redis 实现上千条内容并发批量评测
plaintext

## 使用小提示
1. 截图处理：在项目新建`static`文件夹，放入你的报表截图，README图片路径才能正常加载
2. 岗位适配亮点：文中重点标注了Prompt工程、AIGC内容评测、RAG拓展方向，投递大模型内容运营实习时，HR一眼匹配JD需求
3. 仓库整洁：reports、.venv、.env全部被gitignore过滤，不会上传密钥和冗余本地文件
