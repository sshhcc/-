"""
LangGraph 智能体编排 v4.0
- Agent 推理 + 搜索规划
- RAG 缓存查找节点 (先查库, 避免重复搜索)
- 真实搜索工具 (DDG + Jina Reader + trafilatura)
- Synthesize 综合总结节点
- RAG 存储节点 (搜索结果自动入库)
- MemorySaver Checkpointer 会话持久化
"""
import json
import time
from typing import TypedDict, Annotated, Literal, Optional

from loguru import logger

try:
    from langgraph.graph import StateGraph, END
    from langgraph.graph.message import add_messages
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.prebuilt import ToolNode
    from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
    from langchain_core.tools import tool
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    logger.warning("langgraph 未安装, Agent编排功能将使用降级模式")

    class BaseMessage: pass
    class HumanMessage(BaseMessage):
        def __init__(self, content=""): self.content = content
    class AIMessage(BaseMessage):
        def __init__(self, content=""): self.content = content
    class ToolMessage(BaseMessage):
        def __init__(self, content="", tool_call_id="", name=""):
            self.content = content; self.tool_call_id = tool_call_id; self.name = name
    class SystemMessage(BaseMessage):
        def __init__(self, content=""): self.content = content

    def tool(func):
        return func
    def add_messages(existing: list, new: list) -> list:
        return list(existing) + list(new)
    class StateGraph:
        def __init__(self, *a, **kw): pass
        def add_node(self, *a, **kw): pass
        def set_entry_point(self, *a, **kw): pass
        def add_conditional_edges(self, *a, **kw): pass
        def add_edge(self, *a, **kw): pass
        def compile(self, *a, **kw): return None
    END = "__end__"
    class MemorySaver:
        def __init__(self, *a, **kw): pass
    class ToolNode:
        def __init__(self, *a, **kw): pass

from config import AGENT_CONFIG


# ==================== AgentState ====================

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    module: str
    model_id: str
    tool_calls: list
    pending_tools: list
    session_id: str
    iteration_count: int
    search_plan: list           # 搜索规划: [{query, resource_type, priority}]
    collected_data: list        # 收集到的搜索结果
    rag_cache_hit: bool         # RAG缓存是否命中
    need_search: bool           # 是否需要搜索
    need_more_search: bool      # 是否需要追加搜索


# ==================== 工具定义 ====================

@tool
def search_knowledge_base(query: str) -> str:
    """搜索 ChromaDB 知识库, 获取已存储的就业指导资料。
    适用场景: 查询行业信息、岗位要求、面试经验、薪资数据等。
    """
    try:
        from core.rag_engine import rag_engine
        sources = rag_engine.retrieve(query, top_k=5)
        if not sources:
            return "知识库中暂无相关资料。"
        parts = []
        for i, src in enumerate(sources, 1):
            parts.append(f"[{i}] {src.title} (相关度:{src.relevance_score:.2f})\n{src.content_snippet[:500]}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"知识库搜索失败: {e}"


@tool
def web_search_jobs(keyword: str) -> str:
    """联网搜索最新招聘信息、行业动态。使用真实搜索引擎 (DuckDuckGo)。
    适用场景: 查询最新校招岗位、实时薪资数据、企业招聘动态等。
    """
    try:
        from core.web_search import web_search_engine
        results = web_search_engine.search_with_llm([keyword], max_results=8)
        if not results:
            return f"未找到关于'{keyword}'的相关信息。"
        parts = []
        for i, r in enumerate(results[:8], 1):
            body = r.get("full_content") or r.get("content") or r.get("snippet", "")
            parts.append(f"[{i}] {r.get('title','')}\n  URL: {r.get('url','')}\n  {body[:400]}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"联网搜索失败: {e}"


@tool
def parse_resume_document(file_path: str) -> str:
    """解析简历文档(docx/pdf/txt), 提取文本内容。"""
    try:
        from utils.doc_parser import parse_resume
        return parse_resume(file_path)
    except Exception as e:
        return f"文档解析失败: {e}"


@tool
def analyze_job_market(industry: str, city: str = "") -> str:
    """分析特定行业和城市的就业市场状况。"""
    try:
        from core.web_search import web_search_engine
        kw = f"{industry} {city} 行业分析 就业 2025 2026"
        results = web_search_engine.search_with_llm([kw], max_results=5)
        if not results:
            return f"关于{industry}{city}暂无最新市场分析数据。"
        return "\n".join([f"- {r.get('title','')}: {(r.get('full_content') or r.get('content') or r.get('snippet',''))[:300]}" for r in results[:5]])
    except Exception as e:
        return f"市场分析失败: {e}"


@tool
def search_learning_resources(keyword: str, resource_type: str = "all") -> str:
    """搜索学习资源: 官方文档、GitHub项目、学术论文、在线课程。
    resource_type: official/project/paper/course/all
    """
    try:
        from core.web_search import web_search_engine
        type_keywords = {
            "official": f"{keyword} 官方文档 官网 教程",
            "project": f"{keyword} GitHub 开源项目 实战",
            "paper": f"{keyword} arXiv 论文 学术综述",
            "course": f"{keyword} 在线课程 教程 慕课 B站",
            "all": f"{keyword} 学习资源 官方文档 项目 课程",
        }
        search_kw = type_keywords.get(resource_type, type_keywords["all"])
        results = web_search_engine.search_with_llm([search_kw], max_results=8)
        if not results:
            return f"未找到关于'{keyword}'的学习资源。"
        parts = []
        for i, r in enumerate(results[:8], 1):
            body = r.get("full_content") or r.get("content") or r.get("snippet", "")
            parts.append(f"[{i}] {r.get('title','')}\n  URL: {r.get('url','')}\n  {body[:300]}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"学习资源搜索失败: {e}"


@tool
def integrate_learning_materials(position: str, materials_json: str) -> str:
    """将搜索到的学习资料整合存入知识库。"""
    try:
        from data.knowledge_base import knowledge_base
        materials = json.loads(materials_json)
        stored_count = 0
        for item in materials:
            tech_name = item.get("tech_name", "")
            for rt_key, rt_label in [
                ("official_sites", "official"), ("projects", "project"),
                ("papers", "paper"), ("courses", "course"),
            ]:
                for res in item.get(rt_key, []):
                    if knowledge_base.store_learning_material(
                        position=position, tech_name=tech_name,
                        resource_type=rt_label, title=res.get("title", ""),
                        url=res.get("url", ""), description=res.get("description", ""),
                    ):
                        stored_count += 1
        return f"已成功将{stored_count}条学习资料存入知识库, 关联岗位: {position}"
    except Exception as e:
        return f"学习资料整合失败: {e}"


# 从 search_tools 导入真实搜索工具
try:
    from core.search_tools import tavily_web_search, ddg_web_search, fetch_page_content, search_and_extract
    _has_search_tools = True
except ImportError:
    _has_search_tools = False
    logger.warning("search_tools 未安装, 真实搜索功能不可用")

# 所有工具
AGENT_TOOLS = [
    search_knowledge_base, web_search_jobs, parse_resume_document,
    analyze_job_market, search_learning_resources, integrate_learning_materials,
]
if _has_search_tools:
    AGENT_TOOLS.extend([tavily_web_search, ddg_web_search, fetch_page_content, search_and_extract])


# ==================== 节点函数 ====================

def _get_agent_llm():
    """获取 Agent 可用的 LLM provider"""
    from core.model_router import model_router
    from core.llm_provider import Message, MessageRole, get_cached_provider
    from config import MODEL_CONFIGS

    model_id = "deepseek"
    config = MODEL_CONFIGS.get(model_id, MODEL_CONFIGS.get("qwen", {}))
    provider = get_cached_provider(model_id, config)
    if not provider:
        for fallback_id in ["qwen", "doubao", "kimi"]:
            fb_config = MODEL_CONFIGS.get(fallback_id)
            if fb_config:
                provider = get_cached_provider(fallback_id, fb_config)
                if provider:
                    model_id = fallback_id
                    break
    return provider, model_id


def _get_search_plan_prompt() -> str:
    return """你是一个智能搜索规划助手。收到用户查询后, 你需要:

1. **分析意图**: 用户想找什么? (招聘信息/学习资料/行业报告/薪资数据/面试经验)
2. **规划查询**: 拆解为 2-4 个不同角度的搜索查询词, 中英文各备一份
3. **决定策略**:
   - 快速搜索: top 5 结果,不提取正文 (适合简单查询)
   - 深度搜索: top 10 结果,提取 Top 5 正文 (适合复杂查询)

请严格按以下 JSON 格式输出搜索规划:
```json
{
  "intent": "用户意图分析",
  "search_depth": "quick|deep",
  "queries": [
    {"query": "搜索词1", "resource_type": "all|official|project|paper|course", "priority": 1}
  ]
}
```"""


def _get_synthesize_prompt() -> str:
    return """你是一个知识综合与总结助手。请根据收集到的搜索结果为用户整理一份结构化报告。

要求:
1. 去重去噪: 合并多个来源的重复信息
2. 结构化: 使用分类/表格/优先级排序
3. 可操作: 给出具体建议和行动步骤
4. 标注来源: 关键信息标注出处 URL
5. 如搜索结果不足, 诚实说明并给出补充建议"""


def rag_lookup_node(state: AgentState) -> dict:
    """RAG 缓存查找节点: 先查 ChromaDB, 命中直接返回"""
    from core.rag_engine import rag_engine

    messages = state.get("messages", [])
    if not messages:
        return {"rag_cache_hit": False, "need_search": True}

    last_msg = messages[-1]
    query = last_msg.content if hasattr(last_msg, "content") else str(last_msg)

    try:
        sources = rag_engine.retrieve(query, top_k=5)
        high_relevance = [s for s in sources if s.relevance_score >= 0.85]
        if high_relevance:
            logger.info(f"RAG缓存命中: '{query[:50]}...' ({len(high_relevance)}条)")
            cached_parts = []
            for i, s in enumerate(high_relevance, 1):
                cached_parts.append(f"[{i}] {s.title}\n来源: {s.url or '知识库'}\n{s.content_snippet[:500]}")
            cached_text = "## RAG 缓存命中\n\n" + "\n\n".join(cached_parts)
            return {
                "rag_cache_hit": True,
                "need_search": False,
                "collected_data": [{"from_cache": True, "content": cached_text}],
                "messages": [AIMessage(content=cached_text)],
            }
    except Exception as e:
        logger.debug(f"RAG查找失败: {e}")

    return {"rag_cache_hit": False, "need_search": True}


def agent_node_fn(state: AgentState) -> dict:
    """Agent 推理节点: 搜索规划 + 工具调用决策"""
    from core.llm_provider import Message, MessageRole
    from core.prompt_engine import get_system_prompt

    iteration = state.get("iteration_count", 0) + 1
    if iteration > AGENT_CONFIG["max_agent_iterations"]:
        return {
            "messages": [AIMessage(content="已达到最大推理步数, 基于已有信息为您总结。")],
            "iteration_count": iteration,
            "need_more_search": False,
        }

    model_id = state.get("model_id", "deepseek")
    module = state.get("module", "general_chat")

    # 构建消息
    messages = []
    for m in state.get("messages", []):
        if isinstance(m, HumanMessage):
            messages.append(Message(role=MessageRole.USER, content=m.content))
        elif isinstance(m, AIMessage):
            messages.append(Message(role=MessageRole.ASSISTANT, content=m.content or ""))
        elif isinstance(m, ToolMessage):
            messages.append(Message(
                role=MessageRole.TOOL, content=str(m.content),
                tool_call_id=getattr(m, "tool_call_id", ""),
                name=getattr(m, "name", ""),
            ))

    # 如果已有搜索结果, 用 summarize prompt
    collected = state.get("collected_data", [])
    if collected and not state.get("pending_tools"):
        system_prompt = _get_synthesize_prompt()
        context = "\n\n---\n\n".join([
            f"来源 [{i+1}]:\n{item.get('content', str(item))[:3000]}"
            for i, item in enumerate(collected)
        ])
        messages.append(Message(role=MessageRole.USER, content=f"请综合以下搜索结果并给出结构化报告:\n\n{context}"))
    else:
        system_prompt = get_system_prompt(module, agent_mode=True)

    # 获取 provider
    provider, used_model_id = _get_agent_llm()
    if not provider:
        return {"messages": [AIMessage(content="所有模型当前不可用, 请检查API密钥配置。")], "iteration_count": iteration, "need_more_search": False}

    # 构建工具 schema
    tool_schemas = [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": t.description,
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        }
        for t in AGENT_TOOLS
    ]

    try:
        resp = provider.chat(messages, tools=tool_schemas, system_prompt=system_prompt)
    except Exception as e:
        logger.error(f"Agent LLM调用失败: {e}")
        return {"messages": [AIMessage(content=f"模型调用失败: {e}")], "iteration_count": iteration, "need_more_search": False}

    result = {"iteration_count": iteration}
    if resp.tool_calls:
        result["tool_calls"] = resp.tool_calls
        result["pending_tools"] = list(resp.tool_calls)
        result["messages"] = [AIMessage(
            content=resp.content or "",
            tool_calls=[{
                "id": tc.id, "name": tc.name, "args": tc.arguments,
            } for tc in resp.tool_calls],
        )]
    else:
        result["tool_calls"] = []
        result["pending_tools"] = []
        result["need_more_search"] = False
        result["messages"] = [AIMessage(content=resp.content or "")]

    return result


def tool_result_collector_node(state: AgentState) -> dict:
    """收集工具返回结果, 存入 collected_data"""
    collected = list(state.get("collected_data", []))
    for m in state.get("messages", []):
        if isinstance(m, ToolMessage):
            collected.append({"content": str(m.content), "tool": getattr(m, "name", "unknown")})

    iteration = state.get("iteration_count", 0)
    # 少于 3 轮且还有 pending 工具, 可能需要更多搜索
    need_more = iteration < 3 and bool(state.get("pending_tools"))
    return {"collected_data": collected, "need_more_search": need_more}


def rag_store_node(state: AgentState) -> dict:
    """RAG 存储节点: 搜索结果自动入库"""
    from core.rag_engine import rag_engine
    from datetime import datetime
    import hashlib

    query_text = ""
    for m in state.get("messages", []):
        if isinstance(m, HumanMessage):
            query_text = m.content[:200]
            break

    query_hash = hashlib.md5(query_text.encode()).hexdigest()[:12]
    stored = 0

    for item in state.get("collected_data", []):
        content = item.get("content", "")
        if not content or len(content) < 50:
            continue

        try:
            doc = {
                "content": content[:2000],
                "metadata": {
                    "id": f"agent_{query_hash}_{stored}",
                    "title": f"搜索: {query_text[:60]}",
                    "source_url": "",
                    "keywords": f"agent_search,{query_text[:80]}",
                    "collected_at": datetime.now().isoformat(),
                    "source_type": "agent_search",
                    "query_hash": query_hash,
                },
            }
            rag_engine.add_documents([doc])
            stored += 1
        except Exception as e:
            logger.debug(f"RAG存储单条失败: {e}")

    if stored > 0:
        logger.info(f"Agent RAG存储: {stored} 条")
    return {}


# ==================== 条件边 ====================

def after_rag_lookup(state: AgentState) -> Literal["agent", "end"]:
    """RAG查找后: 命中→结束, 未命中→进入Agent搜索规划"""
    if state.get("rag_cache_hit"):
        return "end"
    return "agent"


def should_continue(state: AgentState) -> Literal["tools", "collect", "end"]:
    """Agent推理后: 有工具调用→tools, 无→合成"""
    pending = state.get("pending_tools", [])
    if pending:
        return "tools"
    if state.get("need_more_search", False):
        return "agent"
    return "collect"


def after_tools(state: AgentState) -> Literal["agent", "rag_store"]:
    """工具执行后: 如果还需要搜索→回到agent, 否则→存储"""
    if state.get("need_more_search"):
        return "agent"
    return "rag_store"


# ==================== 图构建 ====================

def create_agent_graph():
    """创建 v4.0 Agent 执行图"""
    if not LANGGRAPH_AVAILABLE:
        return None

    workflow = StateGraph(AgentState)

    workflow.add_node("rag_lookup", rag_lookup_node)
    workflow.add_node("agent", agent_node_fn)
    workflow.add_node("tools", ToolNode(AGENT_TOOLS))
    workflow.add_node("collect", tool_result_collector_node)
    workflow.add_node("rag_store", rag_store_node)

    workflow.set_entry_point("rag_lookup")

    # RAG查找 → 命中结束, 未命中进入agent
    workflow.add_conditional_edges("rag_lookup", after_rag_lookup, {
        "agent": "agent",
        "end": END,
    })

    # Agent → 工具调用 / 收集 / 结束
    workflow.add_conditional_edges("agent", should_continue, {
        "tools": "tools",
        "collect": "collect",
        "end": END,
    })

    # 工具执行后 → 回到agent继续推理 / 存入RAG
    workflow.add_conditional_edges("tools", after_tools, {
        "agent": "agent",
        "rag_store": "rag_store",
    })

    # 收集节点 → RAG存储
    workflow.add_edge("collect", "rag_store")
    # RAG存储 → 结束
    workflow.add_edge("rag_store", END)

    checkpointer = MemorySaver()
    return workflow.compile(checkpointer=checkpointer)


# 全局单例
agent_graph = None

def get_agent_graph():
    global agent_graph
    if agent_graph is None and LANGGRAPH_AVAILABLE:
        try:
            agent_graph = create_agent_graph()
        except Exception as e:
            logger.error(f"Agent图创建失败: {e}")
    return agent_graph
