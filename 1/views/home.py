"""
首页 v3.0 - 通用对话 + 提示词工程 + 专业级回答
"""
import streamlit as st
from datetime import datetime

from config import AGENT_CONFIG, MODULE_MODEL_CONFIG
from models.schemas import QueryRequest, TaskType
from core.model_router import model_router
from core.rag_engine import rag_engine
from core.prompt_engine import get_system_prompt, build_full_prompt


def _ai_reply(prompt: str):
    """对用户输入调用AI生成专业回复"""
    model_id = st.session_state.get("model_general_chat", "deepseek")

    query_request = QueryRequest(
        query=prompt,
        model_preference=model_id,
        use_rag=st.session_state.get("use_rag", True),
        use_search=st.session_state.get("use_search", False),
    )

    sources = []
    if st.session_state.get("use_rag", True) and rag_engine._init_ok:
        try:
            sources = rag_engine.retrieve(prompt, top_k=5)
            if sources:
                rag_context = rag_engine.build_context_for_llm(prompt, sources)
                query_request.query = f"{rag_context}\n\n用户问题: {prompt}"
        except Exception:
            pass  # RAG 检索失败不影响主流程

    response = model_router.route(query_request, module_name="general_chat")

    st.session_state.chat_history.append({
        "role": "assistant",
        "content": response.answer,
        "sources": response.sources if response.sources else sources,
        "model": response.model_used,
        "response_time_ms": response.response_time_ms,
        "timestamp": datetime.now().isoformat(),
    })


def render_home():
    st.title("🏠 大学生就业指导智能助手")
    st.caption("基于多模型 + 全链路RAG + LangGraph Agent的智能就业指导平台")

    # 欢迎卡片
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.info("📝\n**简历优化**\nAI润色简历\n上传文档解析\nSSE实时日志", icon="📝")
    with col2:
        st.info("💬\n**模拟面试**\n智能面试题\nAI语音面试\n回答评估", icon="💬")
    with col3:
        st.info("📈\n**职业规划**\n行业分析\n发展规划\nAgent智能体", icon="📈")
    with col4:
        st.info("🔍\n**求职匹配**\n岗位推荐\n薪资分析\n联网搜索", icon="🔍")

    st.divider()

    # 通用对话界面
    st.subheader("💡 通用问答")

    # 显示当前使用的模型和提示词模式
    model_display = MODULE_MODEL_CONFIG.get("general_chat", {}).get("default", "deepseek")
    current_model = st.session_state.get("model_general_chat", model_display)
    st.caption(f"🤖 当前模型: **{current_model}** | 📝 专业就业指导模式 | 🔍 RAG: {'开启' if st.session_state.get('use_rag', True) else '关闭'}")

    # 聊天历史
    chat_container = st.container(height=400)
    with chat_container:
        if not st.session_state.chat_history:
            st.markdown("""
            👋 **你好！我是你的就业指导专家，可以帮你:**

            - 📝 优化简历(支持上传DOCX/PDF/TXT)，提升岗位匹配度
            - 💬 生成面试题，AI语音模拟面试
            - 📈 分析行业趋势，规划职业发展(AI Agent驱动)
            - 🔍 推荐合适岗位，联网搜索最新招聘信息
            - 🎤 语音面试(STT→AI→TTS 全链路)

            试试问我: *"计算机专业应届生在北京能拿到多少薪资？"*
            """)

        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg.get("sources"):
                    with st.expander("📎 参考来源"):
                        for src in msg["sources"]:
                            if hasattr(src, 'title'):
                                st.caption(f"- [{src.title}]({src.url})" if src.url else f"- {src.title}")
                            elif isinstance(src, dict):
                                st.caption(f"- {src.get('title', '来源')}")
                if msg.get("model"):
                    st.caption(f"模型: {msg['model']}")

    # 输入框
    if prompt := st.chat_input("输入你的问题..."):
        st.session_state.chat_history.append({
            "role": "user",
            "content": prompt,
            "timestamp": datetime.now().isoformat(),
        })
        with st.spinner("AI正在思考..."):
            _ai_reply(prompt)
        st.rerun()

    # 底部快捷提问
    st.divider()
    st.caption("快捷提问:")
    cols = st.columns(4)
    quick_prompts = [
        "如何写一份优秀的应届生简历？",
        "互联网行业有哪些适合新人的岗位？",
        "面试中如何自我介绍？",
        "考研和就业该怎么选择？",
    ]
    for col, qp in zip(cols, quick_prompts):
        with col:
            if st.button(qp, key=f"qq_{qp[:10]}", use_container_width=True):
                st.session_state.chat_history.append({
                    "role": "user",
                    "content": qp,
                    "timestamp": datetime.now().isoformat(),
                })
                with st.spinner("AI正在思考..."):
                    _ai_reply(qp)
                st.rerun()
