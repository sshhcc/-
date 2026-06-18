"""生成项目文档 Word"""
from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from datetime import datetime

doc = Document()

# 样式
style = doc.styles['Normal']
font = style.font
font.name = '微软雅黑'
font.size = Pt(10.5)
style.paragraph_format.space_after = Pt(4)
style.paragraph_format.line_spacing = 1.5

# 标题
title = doc.add_heading('大学生就业指导 Agent', level=0)
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
sub = doc.add_paragraph()
sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = sub.add_run('基于 LangGraph 的多模型智能就业指导平台\n全链路RAG · 多模型适配 · 联网搜索')
run.font.size = Pt(11)
run.font.color.rgb = RGBColor(100, 100, 100)

doc.add_paragraph()

# 一、项目概述
doc.add_heading('一、项目概述', level=1)
doc.add_paragraph(
    '大学生就业指导 Agent 是一个面向高校学生的全链路智能求职辅助平台，集成知识库管理、'
    '简历智能优化、AI模拟面试、职业规划分析、岗位智能匹配等核心功能。平台采用 Python + '
    'Streamlit 技术栈，基于 LangChain 构建 RAG 增强的 Agent 工作流，支持 DeepSeek、'
    '通义千问、豆包、Kimi 四款国产大模型动态切换与故障自动转移，通过 ChromaDB 实现全链路 '
    'RAG 知识增强，以大模型联网搜索替代传统爬虫实现合规数据采集。'
)
doc.add_paragraph(
    '技术栈：Python · LangChain · ChromaDB · Pydantic · Streamlit · APScheduler · '
    'Sentence-Transformers · OpenAI SDK'
)
doc.add_paragraph('项目目录：E:\\agent  |  版本：v2.0  |  开发周期：2026/06')

doc.add_paragraph()

# 二、核心技术实现
doc.add_heading('二、核心技术实现', level=1)

# 模块1
doc.add_heading('1. 多模型智能路由与适配', level=2)
doc.add_paragraph(
    '构建 ModelRouter 统一路由层，封装 DeepSeek（深度求索）、Qwen（通义千问）、'
    'Doubao（豆包）、Kimi（月之暗面）四款国产大模型的调用接口。四款模型均兼容 OpenAI API '
    '格式，通过统一的 _call_openai_compat() 方法调度，只需配置不同的 api_key 与 base_url '
    '即可零代码切换模型。'
)
items = [
    '任务智能分发：基于关键词规则 + TASK_MODEL_MAPPING 映射表，自动将简历优化、面试题生成、'
    '行业分析、职业规划等不同任务路由到最优模型（简历优化→豆包、逻辑分析→DeepSeek、'
    '面试题→Kimi、职业规划→通义千问）。',
    '故障自动转移：当主模型调用失败时，按 deepseek → qwen → doubao → kimi 优先级链自动'
    '降级到下一个可用模型，保障服务高可用。',
    '性能追踪面板：实时统计各模型的调用次数、平均响应时间、成功率，前端以柱状图可视化展示，'
    '支持用户根据性能数据手动选择偏好模型。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

# 模块2
doc.add_heading('2. 全链路 RAG 知识增强', level=2)
doc.add_paragraph(
    '从数据采集到交互输出全流程嵌入 RAG 检索增强生成能力，确保 AI 回答有据可查、来源可追溯。'
)
items = [
    '向量存储层：基于 ChromaDB 构建持久化向量数据库，使用 Sentence-Transformers '
    '多语言嵌入模型（paraphrase-multilingual-MiniLM-L12-v2）将文档转化为向量。',
    '文档分块策略：采用 RecursiveCharacterTextSplitter 递归分割（chunk_size=1000、'
    'chunk_overlap=200），支持中英文混合文本的语义边界识别。',
    '检索增强生成：用户提问后先通过 similarity_search_with_score 从 ChromaDB 检索 Top-5 '
    '相关文档，经相似度阈值过滤（≥0.7）后作为上下文注入 LLM，生成带知识来源的回答。',
    '延迟初始化：嵌入模型仅在首次检索/写入时加载，避免应用启动时因网络问题阻塞数分钟。',
    '知识溯源：每条回答携带 KnowledgeSource 元数据（source_id、标题、URL、相关性评分、'
    '采集时间），前端可点击展开查看原始信息来源。',
    '缓存与过期清理：内存缓存 + TTL 机制（高频1小时/低频24小时），30天自动清理过期数据。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

# 模块3
doc.add_heading('3. 大模型联网搜索（替代爬虫）', level=2)
doc.add_paragraph(
    '以合规方式实现数据采集——通过大模型 API 的推理能力生成结构化搜索结果，替代传统爬虫方案。'
)
items = [
    'LLM 搜索引擎：构造搜索 Prompt 让大模型以 JSON 格式返回招聘信息、行业报告等数据，'
    '包含标题、来源链接、内容摘要、关键词。',
    '降级搜索方案：LLM 不可用时自动降级为 HTTP + BeautifulSoup 方案，解析知乎等公开页面。',
    '定时采集任务：APScheduler 每日 09:00 自动触发，按预设关键词批量搜索，结果经去重、'
    '分类标记后自动存入 ChromaDB 知识库。',
    '数据时效验证：每 6 小时检查已采集数据的时效性，过期数据触发模型重新联网验证。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

# 模块4
doc.add_heading('4. 统一数据模型（Pydantic）', level=2)
doc.add_paragraph(
    '使用 Pydantic v2 定义统一的输入输出数据模型，确保不同大模型的响应格式一致，'
    '前端无需适配多模型接口。'
)
items = [
    'QueryRequest 统一查询请求：封装问题文本、任务类型枚举、模型偏好、RAG/搜索开关。',
    'AnswerResponse 统一回答响应：包含回答内容、使用模型标识、知识来源列表、置信度、'
    '响应时间、追问建议。',
    '业务请求模型：ResumeRequest、InterviewRequest、CareerPlanRequest、JobMatchRequest，'
    '每个模型携带独立参数约束（题目数量、优化重点、技能列表等）。',
    '枚举类型约束：TaskType（7种任务类型）、ModelProvider（4种模型提供商），确保类型安全。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

# 模块5
doc.add_heading('5. 前端交互与多页面架构', level=2)
doc.add_paragraph(
    '基于 Streamlit 构建响应式 Web 界面，支持实时对话、多页面导航、模型切换与系统监控。'
)
items = [
    '通用问答首页：聊天历史展示、RAG 来源展开查看、快捷提问按钮、AI 自动回复。',
    '简历优化页：STAR 法则润色、多维度评分（结构/匹配度/语言/关键词）、简历模板生成。',
    '模拟面试页：面试题生成（技术面/HR面/群面/行为面试）、模拟面试、回答评估打分、面试技巧。',
    '职业规划页：个性化发展规划、行业深度分析、多方向对比、技能差距分析。',
    '求职匹配页：智能岗位推荐、薪资水平分析、求职全攻略、最新招聘联网搜索。',
    '知识库管理页：语义搜索、条目列表分页浏览、来源分布统计、知识导入导出。',
    '系统设置页：API 密钥配置、模型性能面板、定时任务控制、知识库运维工具。',
    '侧边栏：中文模型名称切换、RAG/搜索功能开关、系统状态概览。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

# 模块6
doc.add_heading('6. 工程化设计', level=2)
doc.add_paragraph(
    '遵循工程化最佳实践，保障项目的可维护性与可扩展性。'
)
items = [
    '配置管理：.env 管理 API 密钥，config.py 集中管理模型参数、RAG 参数、搜索参数，'
    '支持环境变量动态覆盖 base_url。',
    '模块化架构：models（数据模型）/ core（核心引擎）/ services（业务服务）/ views（前端页面）/ '
    'data（数据采集与知识库）/ utils（工具函数）——六层分离，单向依赖。',
    '全局单例模式：ModelRouter、RAGEngine、WebSearchEngine、DataCollector 均采用模块级单例，'
    '避免重复初始化开销。',
    '一键启动：run.bat 自动检查虚拟环境与 .env 配置，一键启动 Streamlit 服务。',
    '独立虚拟环境：AGENT venv 隔离项目依赖，requirements.txt 锁定全部依赖版本号。',
    '延迟初始化：RAG 嵌入模型仅在首次使用时加载，确保应用秒级启动。',
]
for item in items:
    doc.add_paragraph(item, style='List Bullet')

doc.add_paragraph()

# 三、项目架构
doc.add_heading('三、项目架构', level=1)
doc.add_paragraph('项目采用六层模块化架构，各层职责清晰、单向依赖：')

table = doc.add_table(rows=8, cols=3)
table.style = 'Light Grid Accent 1'
hdr = table.rows[0].cells
hdr[0].text = '层级'
hdr[1].text = '目录'
hdr[2].text = '职责'

rows_data = [
    ('前端层', 'views/', 'Streamlit 页面：首页对话、简历优化、模拟面试、职业规划、求职匹配、知识库、设置'),
    ('服务层', 'services/', '业务逻辑：ResumeService、InterviewService、CareerService、JobService'),
    ('核心引擎层', 'core/', '核心能力：ModelRouter（多模型路由）、RAGEngine（检索增强）、WebSearchEngine（联网搜索）'),
    ('数据层', 'data/', '数据管理：DataCollector（定时采集）、KnowledgeBase（知识库CRUD）'),
    ('模型层', 'models/', 'Pydantic 数据模型：QueryRequest、AnswerResponse、KnowledgeSource 等'),
    ('配置层', 'config.py', '全局配置：模型参数、RAG参数、搜索参数、Agent配置'),
    ('工具层', 'utils/', '辅助函数：文本清洗、关键词提取、格式转换、上下文构建'),
]
for i, (layer, path, desc) in enumerate(rows_data, 1):
    row = table.rows[i].cells
    row[0].text = layer
    row[1].text = path
    row[2].text = desc

doc.add_paragraph()

# 四、功能清单
doc.add_heading('四、功能清单', level=1)

features = [
    ('简历智能优化', 'STAR法则改写、关键词匹配、AI评分、模板生成'),
    ('AI模拟面试', '面试题生成（技术面/HR面/群面）、模拟面试、回答评估、面试技巧'),
    ('职业规划', '个性化发展规划、行业深度分析、方向对比、技能差距分析'),
    ('求职匹配', '岗位智能推荐、薪资水平分析、求职全攻略、最新招聘搜索'),
    ('知识库管理', '语义搜索、条目管理、导出JSON/CSV、数据溯源'),
    ('多模型切换', '4款国产大模型、任务智能分发、故障自动转移、性能监控面板'),
    ('全链路RAG', '向量存储、文档分块、检索增强、知识溯源、TTL缓存、过期清理'),
    ('联网搜索', 'LLM驱动搜索、定时采集、数据验证、降级方案'),
    ('系统管理', 'API密钥配置、模型性能对比图、定时任务控制、知识库运维'),
]
for i, (name, desc) in enumerate(features, 1):
    p = doc.add_paragraph()
    run = p.add_run(f'{i}. {name}：')
    run.bold = True
    p.add_run(desc)

doc.add_paragraph()

# 五、大模型适配
doc.add_heading('五、大模型适配清单', level=1)

model_table = doc.add_table(rows=5, cols=5)
model_table.style = 'Light Grid Accent 1'
hdr = model_table.rows[0].cells
hdr[0].text = '模型'
hdr[1].text = '厂商'
hdr[2].text = 'API格式'
hdr[3].text = '擅长领域'
hdr[4].text = '默认分配任务'

model_data = [
    ('DeepSeek', '深度求索', 'OpenAI兼容', '逻辑推理、代码生成、长文本分析', '行业分析、薪资查询、默认对话'),
    ('通义千问', '阿里云', 'OpenAI兼容\n(DashScope)', '中文理解、创意写作、知识问答', '职业规划'),
    ('豆包', '字节跳动', 'OpenAI兼容\n(火山引擎)', '中文对话、内容生成、文本润色', '简历优化、岗位匹配'),
    ('Kimi', '月之暗面', 'OpenAI兼容\n(Moonshot)', '长文本处理、多轮对话', '面试题生成'),
]
for i, (name, vendor, api, strengths, tasks) in enumerate(model_data, 1):
    row = model_table.rows[i].cells
    row[0].text = name
    row[1].text = vendor
    row[2].text = api
    row[3].text = strengths
    row[4].text = tasks

doc.add_paragraph()

# 六、项目目录结构
doc.add_heading('六、项目目录结构', level=1)

code = """E:\\agent\\
├── app.py                      # Streamlit 主入口
├── config.py                   # 全局配置（模型/RAG/搜索/Agent）
├── run.bat                     # 一键启动脚本
├── requirements.txt            # 依赖清单
├── .env / .env.template        # API密钥配置
├── models/
│   ├── __init__.py
│   └── schemas.py              # Pydantic统一数据模型
├── core/
│   ├── __init__.py
│   ├── model_router.py         # 多模型路由与故障转移
│   ├── rag_engine.py           # 全链路RAG引擎
│   └── web_search.py           # 大模型联网搜索
├── services/
│   ├── __init__.py
│   ├── resume_service.py       # 简历优化服务
│   ├── interview_service.py    # 面试准备服务
│   ├── career_service.py       # 职业规划服务
│   └── job_service.py          # 求职匹配服务
├── data/
│   ├── __init__.py
│   ├── collector.py            # 定时数据采集器
│   └── knowledge_base.py       # 知识库管理
├── views/
│   ├── __init__.py
│   ├── home.py                 # 首页（通用对话）
│   ├── resume.py               # 简历优化页
│   ├── interview.py            # 模拟面试页
│   ├── career.py               # 职业规划页
│   ├── job_search.py           # 求职匹配页
│   ├── knowledge.py            # 知识库页
│   └── settings.py             # 系统设置页
└── utils/
    ├── __init__.py
    └── helpers.py               # 工具函数"""

p = doc.add_paragraph()
run = p.add_run(code)
run.font.name = 'Consolas'
run.font.size = Pt(8)

doc.add_paragraph()

# 七、快速开始
doc.add_heading('七、快速开始', level=1)
doc.add_paragraph('1.  配置 API 密钥：编辑 E:\\agent\\.env 文件，填入各模型的 API Key')
doc.add_paragraph('2.  启动应用：双击 E:\\agent\\run.bat，或终端执行：')
p = doc.add_paragraph()
run = p.add_run('    cd E:\\agent && AGENT\\Scripts\\streamlit run app.py')
run.font.name = 'Consolas'
run.font.size = Pt(9)
doc.add_paragraph('3.  打开浏览器访问 http://localhost:8501')
doc.add_paragraph('4.  在「设置」页面配置各模型密钥，选择偏好模型后即可使用全部功能')

doc.add_paragraph()
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = p.add_run(f'— 文档生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M")}  —  '
                f'大学生就业指导 Agent v2.0 —')
run.font.size = Pt(8)
run.font.color.rgb = RGBColor(150, 150, 150)

# 保存
output_path = r'C:\Users\Admin\Desktop\大学生就业指导Agent_项目文档.docx'
doc.save(output_path)
print(f'[OK] 文档已保存到桌面: {output_path}')
