"""
设置页面 v3.0 - 每模块独立模型配置 + 语音设置 + API密钥 + 系统监控
"""
import os
import streamlit as st
import pandas as pd

from config import MODEL_CONFIGS, MODULE_MODEL_CONFIG, VOICE_CONFIG, API_CONFIG
from core.model_router import model_router
from core.rag_engine import rag_engine
from core.prompt_engine import get_module_prompt_info
from data.collector import data_collector
from data.knowledge_base import knowledge_base


def render_settings_page():
    st.title("⚙️  系统设置")
    st.caption("API密钥 · 每模块模型选择 · 语音配置 · 系统监控")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🔑 API密钥", "🤖 模块模型", "🎤 语音配置", "📊 系统监控", "🛠️ 运维工具"
    ])

    with tab1:
        render_api_keys_tab()
    with tab2:
        render_module_model_tab()
    with tab3:
        render_voice_config_tab()
    with tab4:
        render_monitoring_tab()
    with tab5:
        render_tools_tab()


def render_api_keys_tab():
    st.subheader("🔑 API 密钥配置")
    st.caption("密钥仅保存在当前会话环境变量中，不会持久化到文件")

    api_keys = {
        "DeepSeek": ("DEEPSEEK_API_KEY", "sk-...", "https://platform.deepseek.com/api_keys"),
        "DeepSeek Base URL": ("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1", ""),
        "通义千问 (Qwen)": ("QWEN_API_KEY", "sk-...", "https://bailian.console.aliyun.com/"),
        "通义千问 Base URL": ("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1", ""),
        "豆包 (Doubao)": ("DOUBAO_API_KEY", "sk-...", "https://console.volcengine.com/ark/"),
        "豆包 Base URL": ("DOUBAO_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3", ""),
        "Kimi (月之暗面)": ("KIMI_API_KEY", "sk-...", "https://platform.moonshot.cn/"),
        "Kimi Base URL": ("KIMI_BASE_URL", "https://api.moonshot.cn/v1", ""),
        "讯飞 App ID": ("IFLYTEK_APP_ID", "", "https://console.xfyun.cn/"),
        "讯飞 API Key": ("IFLYTEK_API_KEY", "", ""),
        "讯飞 API Secret": ("IFLYTEK_API_SECRET", "", ""),
        "百度语音 App ID": ("BAIDU_SPEECH_APP_ID", "", "https://console.bce.baidu.com/"),
        "百度语音 API Key": ("BAIDU_SPEECH_API_KEY", "", ""),
        "百度语音 Secret Key": ("BAIDU_SPEECH_SECRET_KEY", "", ""),
    }

    for label, (env_var, placeholder, help_url) in api_keys.items():
        col1, col2 = st.columns([3, 1])
        with col1:
            current_val = os.getenv(env_var, "")
            new_val = st.text_input(
                f"{label} ({env_var})",
                type="password",
                placeholder=placeholder,
                value="••••" + str(current_val)[-4:] if current_val else "",
                help=f"获取地址: {help_url}" if help_url else None,
                key=f"api_{env_var}",
            )
        with col2:
            is_set = bool(current_val)
            st.caption(f"{'✅ 已配置' if is_set else '❌ 未配置'}")

        if new_val and not new_val.startswith("••••"):
            os.environ[env_var] = new_val

    if st.button("💾 应用配置", type="primary"):
        st.success("API密钥已更新(当前会话生效)")
        st.rerun()


def render_module_model_tab():
    st.subheader("🤖 每功能模块独立模型配置")
    st.caption("每个功能模块可独立从4个大模型中切换，互不影响")

    display_names = {
        "deepseek": "DeepSeek 深度求索 (逻辑推理/代码)",
        "qwen": "通义千问 Qwen (中文理解/知识问答)",
        "doubao": "豆包 Doubao (内容生成/文本润色)",
        "kimi": "Kimi 月之暗面 (长文本/面试题)",
    }

    for module_name, cfg in MODULE_MODEL_CONFIG.items():
        st.markdown(f"#### {cfg['display_name']}模块")
        col1, col2, col3 = st.columns([2, 2, 1])
        with col1:
            current = st.session_state.get(f"model_{module_name}", cfg["default"])
            options = [display_names.get(m, m) for m in cfg["available"]]
            default_idx = cfg["available"].index(current) if current in cfg["available"] else 0
            selected_display = st.selectbox(
                f"{cfg['display_name']}使用模型",
                options=options,
                index=default_idx,
                key=f"module_model_{module_name}",
                label_visibility="collapsed",
            )
            selected_id = cfg["available"][options.index(selected_display)]
            st.session_state[f"model_{module_name}"] = selected_id
        with col2:
            st.caption(f"默认: {display_names.get(cfg['default'], cfg['default'])}")
        with col3:
            is_available = os.getenv(MODEL_CONFIGS.get(selected_id, {}).get("api_key_env", ""), "")
            st.caption("✅ 可用" if is_available else "❌ 未配置密钥")

        st.divider()

    # 提示词信息
    st.subheader("📝 提示词工程配置")
    prompt_info = get_module_prompt_info()
    for info in prompt_info:
        with st.expander(f"{info['display_name']} - {info['description']}"):
            st.caption("使用专业就业指导提示词模板，含Few-shot示例，确保回答专业、结构化、可操作。")


def render_voice_config_tab():
    st.subheader("🎤 语音服务配置")
    st.caption("讯飞/百度双语音服务，支持运行时自动降级")

    st.markdown("### 讯飞语音 (iFlytek)")
    iflytek = VOICE_CONFIG.get("iflytek", {})
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("App ID", "已配置" if iflytek.get("app_id") else "未配置")
    with col2:
        st.metric("API Key", "已配置" if iflytek.get("api_key") else "未配置")
    with col3:
        st.metric("STT接口", "WebSocket")
    st.caption(f"TTS接口: {iflytek.get('tts_url', 'N/A')}")

    st.divider()
    st.markdown("### 百度语音 (Baidu)")
    baidu = VOICE_CONFIG.get("baidu", {})
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("App ID", "已配置" if baidu.get("app_id") else "未配置")
    with col2:
        st.metric("API Key", "已配置" if baidu.get("api_key") else "未配置")
    with col3:
        st.metric("接口类型", "REST API")
    st.caption(f"STT: {baidu.get('stt_url', 'N/A')} | TTS: {baidu.get('tts_url', 'N/A')}")

    st.divider()
    st.markdown("### 降级策略")
    st.info(f"""
    **主服务:** {VOICE_CONFIG.get('primary_provider', 'iflytek')}
    **备用服务:** {VOICE_CONFIG.get('fallback_provider', 'baidu')}

    主服务异常时自动切换到备用服务，确保语音面试不中断。
    """)

    st.markdown("### TTS音色参数")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("默认音色", VOICE_CONFIG.get("tts_voice", "xiaoyan"))
    with col2:
        st.metric("语速", VOICE_CONFIG.get("tts_speed", 50))
    with col3:
        st.metric("采样率", f"{VOICE_CONFIG.get('stt_sample_rate', 16000)}Hz")


def render_monitoring_tab():
    st.subheader("📊 系统监控")

    # 模型状态
    st.markdown("### 🤖 模型状态")
    models = model_router.get_available_models()
    if models:
        data = []
        for m in models:
            data.append({
                "模型ID": m.model_id,
                "提供商": m.provider,
                "可用": "✅" if m.is_available else "❌",
                "平均响应(ms)": f"{m.avg_response_time_ms:.0f}",
                "成功率": f"{m.success_rate:.1%}",
            })
        st.dataframe(pd.DataFrame(data), use_container_width=True, hide_index=True)

        st.divider()
        chart_data = pd.DataFrame({
            "模型": [m.model_id for m in models],
            "平均响应(ms)": [m.avg_response_time_ms for m in models],
            "成功率(%)": [m.success_rate * 100 for m in models],
        })
        col1, col2 = st.columns(2)
        with col1:
            st.bar_chart(chart_data, x="模型", y="平均响应(ms)")
        with col2:
            st.bar_chart(chart_data, x="模型", y="成功率(%)")

    # 知识库状态
    st.divider()
    st.markdown("### 📚 知识库")
    kb_stats = knowledge_base.get_stats()
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("向量文档数", kb_stats.get("total_docs", 0))
    with col2:
        st.metric("手动条目", kb_stats.get("manual_entries", 0))
    with col3:
        st.metric("状态", kb_stats.get("status", "未知"))

    # API服务状态
    st.divider()
    st.markdown("### 🌐 API服务")
    col1, col2 = st.columns(2)
    with col1:
        st.metric("Streamlit", f"http://localhost:{API_CONFIG['streamlit_port']}")
    with col2:
        st.metric("FastAPI(WS/SSE)", f"http://localhost:{API_CONFIG['fastapi_port']}")

    # 数据采集
    st.divider()
    collector_stats = data_collector.get_stats()
    col1, col2 = st.columns(2)
    with col1:
        st.metric("总采集次数", collector_stats["total_collections"])
    with col2:
        st.metric("定时任务", "运行中" if collector_stats["scheduler_running"] else "已停止")


def render_tools_tab():
    st.subheader("🛠️ 运维工具")

    st.markdown("### 🔄 手动触发数据采集")
    col1, col2 = st.columns([3, 1])
    with col1:
        custom_keywords = st.text_input(
            "搜索关键词(逗号分隔，留空使用默认)",
            placeholder="如: AI产品经理招聘, 2025校招",
            key="tools_keywords",
        )

    if st.button("🔄 立即采集数据", type="primary"):
        with st.spinner("正在采集数据..."):
            keywords = (
                [k.strip() for k in custom_keywords.split(",") if k.strip()]
                if custom_keywords else None
            )
            result = data_collector.collect_now(keywords=keywords)
        if result["status"] == "success":
            st.success(f"采集完成! 搜索到 {result['results_count']} 条, 入库 {result['stored_count']} 条")
            if result.get("sample"):
                with st.expander("数据样本"):
                    for item in result["sample"][:3]:
                        st.markdown(f"**{item.get('title', 'N/A')}**")
                        st.caption(item.get("content", "")[:200])
        else:
            st.warning("未获取到数据")

    st.divider()
    st.markdown("### 📚 知识库运维")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("📤 导出JSON", use_container_width=True):
            export_path = knowledge_base.export_knowledge("json")
            st.success(f"已导出: {export_path}")
    with col2:
        if st.button("📤 导出CSV", use_container_width=True):
            export_path = knowledge_base.export_knowledge("csv")
            st.success(f"已导出: {export_path}")
    with col3:
        if st.button("🗑️ 重置", type="secondary", use_container_width=True):
            confirm = st.checkbox("确认重置？不可恢复")
            if confirm:
                knowledge_base.reset_knowledge_base()
                st.success("知识库已重置")
                st.rerun()

    st.divider()
    st.markdown("### ⏰ 定时任务控制")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("▶️ 启动定时采集", use_container_width=True):
            data_collector.start_scheduled_tasks()
            st.success("已启动")
    with col2:
        if st.button("⏸️ 停止定时采集", use_container_width=True):
            data_collector.stop_scheduled_tasks()
            st.success("已停止")

    st.divider()
    st.markdown("### ➕ 手动添加知识")
    man_title = st.text_input("标题", key="man_title")
    man_content = st.text_area("内容", height=150, key="man_content")
    man_url = st.text_input("来源URL(可选)", key="man_url")
    man_keywords = st.text_input("关键词(逗号分隔)", key="man_kw")

    if st.button("➕ 添加到知识库", type="primary"):
        if not man_title.strip() or not man_content.strip():
            st.error("标题和内容为必填")
        else:
            success = knowledge_base.add_manual_entry(
                title=man_title, content=man_content, url=man_url, keywords=man_keywords,
            )
            if success:
                st.success("已添加到知识库")
            else:
                st.error("添加失败")

    st.divider()
    st.markdown("### 🧠 Agent状态")
    st.caption(f"Agent迭代上限: {__import__('config').AGENT_CONFIG['max_agent_iterations']}")
    st.caption(f"工具并行: {'开启' if __import__('config').AGENT_CONFIG['enable_tool_parallel'] else '关闭'}")
