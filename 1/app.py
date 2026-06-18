"""
大学生就业指导 Agent v3.0 - 主入口应用
Streamlit Web UI + FastAPI (WebSocket/SSE) 双服务并行
"""
import sys
import os
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import streamlit as st

st.set_page_config(
    page_title="大学生就业指导智能助手",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

from views.home import render_home
from views.resume import render_resume_page
from views.interview import render_interview_page
from views.career import render_career_page
from views.settings import render_settings_page
from views.knowledge import render_knowledge_page

from config import AGENT_CONFIG, MODEL_CONFIGS, MODULE_MODEL_CONFIG, API_CONFIG
from core.model_router import model_router
from data.collector import data_collector


def _prewarm_services():
    """后台预热关键服务，避免首次请求阻塞UI"""
    try:
        from core.rag_engine import rag_engine
        rag_engine.prewarm()
    except Exception:
        pass


def init_session_state():
    """初始化会话状态"""
    # 每模块独立模型存储
    module_models = {}
    for module_name, cfg in MODULE_MODEL_CONFIG.items():
        module_models[f"model_{module_name}"] = cfg["default"]

    defaults = {
        "current_page": "首页",
        "chat_history": [],
        "selected_model": "deepseek",
        "use_rag": True,
        "use_search": False,
        "scheduler_started": False,
        "services_prewarmed": False,
        "theme": "light",
        **module_models,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def start_fastapi():
    """在后台线程启动 FastAPI (WebSocket + SSE)"""
    import uvicorn
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    app = FastAPI(title="Agent API", version="3.0.0")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    from api.websocket_handler import router as ws_router
    from api.sse_handler import router as sse_router
    app.include_router(ws_router)
    app.include_router(sse_router)

    @app.get("/health")
    def health():
        return {"status": "ok", "version": "3.0.0"}

    uvicorn.run(
        app,
        host=API_CONFIG["fastapi_host"],
        port=API_CONFIG["fastapi_port"],
        log_level="info",
    )


def render_sidebar():
    """渲染侧边栏导航"""
    with st.sidebar:
        st.image("https://img.icons8.com/color/96/graduation-cap.png", width=80)
        st.title("🎓 就业指导助手")
        st.caption(f"v{AGENT_CONFIG['app_version']} | 多模型 · RAG · AI语音 · Agent")

        st.divider()

        pages = {
            "🏠 首页": "首页",
            "📝 简历优化": "简历优化",
            "💬 模拟面试": "模拟面试",
            "📈 职业规划与求职": "职业规划",
            "📚 知识库": "知识库",
            "⚙️ 设置": "设置",
        }

        for label, page_name in pages.items():
            if st.button(label, use_container_width=True,
                        type="primary" if st.session_state.current_page == page_name else "secondary"):
                st.session_state.current_page = page_name
                st.rerun()

        st.divider()

        st.subheader("📊 系统状态")
        available_models = model_router.get_available_models()
        active_count = sum(1 for m in available_models if m.is_available)

        col1, col2 = st.columns(2)
        with col1:
            st.metric("可用模型", f"{active_count}/{len(available_models)}")
        with col2:
            from core.rag_engine import rag_engine
            if rag_engine._init_ok:
                st.metric("RAG引擎", "就绪")
            elif rag_engine._init_attempted and rag_engine._init_error:
                st.metric("RAG引擎", "不可用")
            else:
                st.metric("RAG引擎", "预热中")

        # 快速切换模型
        st.divider()
        st.subheader("🤖 通用问答模型")
        display_map = {}
        for m in available_models:
            config = MODEL_CONFIGS.get(m.model_id, {})
            display_map[config.get("display_name", m.model_id)] = m.model_id

        display_names = list(display_map.keys())
        current = st.session_state.get("model_general_chat", "deepseek")
        current_display = next(
            (dn for dn, mid in display_map.items() if mid == current),
            display_names[0] if display_names else ""
        )

        selected_display = st.selectbox(
            "当前模型",
            options=display_names,
            index=display_names.index(current_display) if current_display in display_names else 0,
            key="sidebar_model",
        )
        if selected_display in display_map:
            selected = display_map[selected_display]
            if selected != st.session_state.get("model_general_chat"):
                st.session_state.model_general_chat = selected

        st.divider()
        st.subheader("🔧 功能开关")
        st.session_state.use_rag = st.toggle("RAG知识增强", value=st.session_state.use_rag)
        st.session_state.use_search = st.toggle("联网搜索", value=st.session_state.use_search)

        st.divider()
        st.caption("💡 提示: 请先在设置页面配置API密钥")
        st.caption(f"API服务端口: {API_CONFIG['fastapi_port']}")


def main():
    """主函数"""
    # 启动FastAPI(仅一次)
    if "fastapi_started" not in st.session_state:
        thread = threading.Thread(target=start_fastapi, daemon=True)
        thread.start()
        st.session_state.fastapi_started = True

    init_session_state()
    render_sidebar()

    # 后台预热RAG嵌入模型，避免首次请求阻塞UI
    if not st.session_state.get("services_prewarmed"):
        _prewarm_services()
        st.session_state.services_prewarmed = True

    if not st.session_state.scheduler_started:
        try:
            data_collector.start_scheduled_tasks()
            st.session_state.scheduler_started = True
        except Exception:
            pass

    page = st.session_state.current_page
    if page == "首页":
        render_home()
    elif page == "简历优化":
        render_resume_page()
    elif page == "模拟面试":
        render_interview_page()
    elif page == "职业规划":
        render_career_page()
    elif page == "知识库":
        render_knowledge_page()
    elif page == "设置":
        render_settings_page()


if __name__ == "__main__":
    main()
