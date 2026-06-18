# -*- coding: utf-8 -*-
"""Insert new project experience into resume docx"""
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

doc = Document(r'C:\Users\Admin\Desktop\个人简历 - 优化版.docx')

# Find key paragraph indices
heading_idx = None
campus_idx = None
for i, para in enumerate(doc.paragraphs):
    if '项目经历' in para.text or '项目经验' in para.text:
        heading_idx = i
    if '校园经历' in para.text:
        campus_idx = i

print(f"项目经历 heading: {heading_idx}, 校园经历: {campus_idx}")

# Find the end of the existing project (paragraph just before 校园经历)
insert_after_idx = campus_idx - 1
print(f"Will insert after paragraph {insert_after_idx}: {doc.paragraphs[insert_after_idx].text[:80]}...")

body = doc.element.body

def make_paragraph(text, bold=False, font_size=Pt(10.5), font_name='微软雅黑'):
    """Create a new paragraph XML element"""
    p = OxmlElement('w:p')

    # Paragraph properties
    pPr = OxmlElement('w:pPr')
    spacing = OxmlElement('w:spacing')
    spacing.set(qn('w:after'), '80')
    spacing.set(qn('w:line'), '360')
    spacing.set(qn('w:lineRule'), 'auto')
    pPr.append(spacing)
    p.append(pPr)

    # Run
    r = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')

    # Font
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:ascii'), font_name)
    rFonts.set(qn('w:hAnsi'), font_name)
    rFonts.set(qn('w:eastAsia'), font_name)
    rPr.append(rFonts)

    # Font size (half-points)
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), str(int(font_size.pt * 2)))
    rPr.append(sz)

    if bold:
        b = OxmlElement('w:b')
        rPr.append(b)

    r.append(rPr)

    # Text
    t = OxmlElement('w:t')
    t.set(qn('xml:space'), 'preserve')
    t.text = text
    r.append(t)

    p.append(r)
    return p

# New project experience content
new_paragraphs = [
    "大学生就业指导Agent —— 全链路AI求职辅助平台 | Python、Streamlit、LangChain | 2026/04 - 2026/06",
    "技术栈：Python · Streamlit · LangChain · ChromaDB · Pydantic · OpenAI SDK · Sentence-Transformers · BeautifulSoup4 · APScheduler",
    "1. 多模型智能路由与故障转移：构建 ModelRouter 统一路由层，封装 DeepSeek（深度求索）、通义千问（Qwen）、豆包（Doubao）、Kimi（月之暗面）四款国产大模型的调用接口，均采用 OpenAI 兼容协议，配置不同 api_key 与 base_url 即可零代码切换；基于关键词规则与 TASK_MODEL_MAPPING 映射表实现任务智能分发（简历优化→豆包、面试题→Kimi、逻辑分析→DeepSeek、职业规划→千问）；当前模型调用失败时按优先级链自动故障转移至下一个可用模型，实时统计各模型调用次数、成功率与平均响应时间并在前端可视化展示。",
    "2. 全链路 RAG 知识增强引擎：基于 ChromaDB 构建持久化向量数据库，使用 Sentence-Transformers paraphrase-multilingual-MiniLM-L12-v2 多语言嵌入模型进行文档向量化；采用 RecursiveCharacterTextSplitter 递归分割策略，结合中英文语义分隔符（句号、感叹号、问号、分号、逗号、换行）实现智能分块（chunk_size=1000、chunk_overlap=200）；用户提问后先通过 similarity_search_with_score 检索 Top-5 相关文档，经相似度阈值过滤（≥0.7）后作为上下文注入 LLM Prompt，生成附带 KnowledgeSource 元数据（来源ID、标题、URL、相关性评分、采集时间）的可溯源回答；采用延迟初始化策略——嵌入模型仅在首次检索/写入时加载，确保应用秒级启动；内存缓存 + TTL 机制（高频1小时/低频24小时）加速重复查询，30天自动清理过期向量数据。",
    "3. 大模型联网搜索与合规数据采集：以大模型 API 推理能力生成结构化搜索结果替代传统爬虫——构造搜索 Prompt 让模型以 JSON 格式返回招聘信息、行业报告等结构化数据（含标题、来源链接、内容摘要、关键词）；LLM 不可用时自动降级为 HTTP + BeautifulSoup 方案解析知乎等公开页面；APScheduler 每日09:00定时触发批量搜索任务，结果经 URL 去重、数据类型自动分类（招聘/薪资/面经/行业报告/政策）后自动存入 ChromaDB 知识库；每6小时自动验证已采集数据时效性，过期数据触发模型重新联网验证。",
    "4. Pydantic 统一数据模型与类型约束：使用 Pydantic v2 定义 7 类枚举约束（TaskType 含7种任务类型、ModelProvider 含4种模型提供商）的嵌套数据模型——QueryRequest 封装问题文本、任务类型、模型偏好及 RAG/搜索开关；AnswerResponse 包含回答内容、模型标识、KnowledgeSource 列表、置信度、响应时间与追问建议；ResumeRequest、InterviewRequest、CareerPlanRequest、JobMatchRequest 等业务请求模型各自携带独立参数校验约束，统一四款大模型的输入输出格式，前端无需适配多模型接口差异。",
    "5. Streamlit 多页面交互架构：构建首页通用对话（聊天历史展示、RAG 来源展开查看、快捷提问）、简历优化（STAR 法则润色 + 多维度评分：结构完整性/内容匹配度/语言表达/关键词优化）、模拟面试（技术面/HR面/群面/行为面试四种类型 + 回答评估打分）、职业规划（个性化发展规划 + 行业深度分析 + 技能差距分析）、求职匹配（智能岗位推荐 + 薪资水平分析 + 求职全攻略）、知识库管理（语义搜索 + 分页浏览 + 来源分布统计）、系统设置（API密钥配置 + 模型性能对比图 + 定时任务控制）七大功能页面；侧边栏集成中文模型名称切换、RAG/搜索功能开关与系统状态概览。",
    "6. 工程化设计与模块架构：采用六层模块化架构——models（Pydantic 数据模型）/ core（ModelRouter 多模型路由、RAGEngine 检索增强、WebSearchEngine 联网搜索三大核心引擎）/ services（ResumeService、InterviewService、CareerService、JobService 四大业务服务）/ views（7个 Streamlit 前端页面）/ data（DataCollector 定时采集、KnowledgeBase 知识库 CRUD）/ utils（工具函数）——各层单向依赖、职责清晰；ModelRouter、RAGEngine、WebSearchEngine 采用模块级全局单例模式避免重复初始化开销；.env 管理 API 密钥 + config.py 集中管理模型/RAG/搜索/Agent 全部参数的双层配置方案，支持环境变量动态覆盖 base_url；独立虚拟环境（AGENT/venv）隔离项目依赖，run.bat 自动检查环境与配置后一键启动 Streamlit 服务。",
]

# Get reference element (last paragraph of existing project: insert_after_idx)
ref_element = doc.paragraphs[insert_after_idx]._element
body_children = list(body)
ref_pos = body_children.index(ref_element)

# Insert blank line before new project
blank_p = make_paragraph("", bold=False)
body.insert(ref_pos + 1, blank_p)

# Update reference position since we inserted one element
body_children = list(body)
ref_pos = body_children.index(ref_element)

# Insert all new paragraphs after the blank line
for i, text in enumerate(new_paragraphs):
    new_p = make_paragraph(text, bold=(i < 2))  # first 2 lines bold (title + tech stack)
    body.insert(ref_pos + 2 + i, new_p)

# Save
output_path = r'C:\Users\Admin\Desktop\个人简历 - 优化版.docx'
doc.save(output_path)
print(f'[OK] Saved to {output_path}')
