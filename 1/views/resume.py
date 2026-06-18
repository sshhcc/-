"""
简历优化页面 v3.0 - 文件上传 + 多文档解析 + SSE实时日志 + 智能优化
"""
import streamlit as st
import requests
import json
import io
from pathlib import Path

from models.schemas import ResumeRequest
from services.resume_service import resume_service
from utils.doc_parser import parse_resume
from config import API_CONFIG

MODEL_NAME_MAP = {
    "DeepSeek 深度求索": "deepseek",
    "通义千问 (Qwen)": "qwen",
    "豆包 (Doubao)": "doubao",
    "Kimi 月之暗面": "kimi",
}


def render_resume_page():
    st.title("📝 简历智能优化")
    st.caption("AI驱动 · 多文档解析 · SSE实时日志 · STAR法则 · 关键词匹配")

    tab1, tab2, tab3, tab4 = st.tabs(["📤 上传简历文档", "✏️ 手动输入优化", "📊 简历分析", "📋 简历模板"])

    with tab1:
        render_upload_tab()
    with tab2:
        render_optimize_tab()
    with tab3:
        render_analyze_tab()
    with tab4:
        render_template_tab()


def render_upload_tab():
    st.subheader("📤 上传简历文档 (智能解析)")
    st.caption("支持 PDF / DOCX / TXT 格式，AI自动解析+优化")

    uploaded_file = st.file_uploader(
        "选择简历文件",
        type=["pdf", "docx", "txt"],
        help="支持PDF、Word、纯文本格式",
        key="resume_upload",
    )

    col1, col2 = st.columns(2)
    with col1:
        target_position = st.text_input("目标岗位", placeholder="如: 后端开发工程师", key="up_target_pos")
    with col2:
        target_industry = st.text_input("目标行业", placeholder="如: 互联网", key="up_target_ind")

    model_pref = st.selectbox(
        "偏好模型",
        options=["模块默认", "DeepSeek 深度求索", "通义千问 (Qwen)", "豆包 (Doubao)", "Kimi 月之暗面"],
        index=0,
        key="up_model",
    )

    use_sse = st.checkbox("SSE实时日志(查看优化过程)", value=True, key="up_sse")

    if uploaded_file is not None:
        # 显示文件信息
        file_size_kb = len(uploaded_file.getvalue()) / 1024
        st.info(f"📎 已选择: **{uploaded_file.name}** ({file_size_kb:.1f} KB)")

        if st.button("🚀 解析并优化", type="primary", use_container_width=True):
            with st.spinner("正在解析文档..."):
                try:
                    # 解析文档
                    file_bytes = uploaded_file.read()
                    ext = Path(uploaded_file.name).suffix.lower()
                    file_content = parse_resume(file_bytes)

                    st.success(f"文档解析成功! 提取 {len(file_content)} 字符")
                except Exception as e:
                    st.error(f"文档解析失败: {e}")
                    return

            # 显示解析的原始内容
            with st.expander("📄 解析的原始内容"):
                st.text(file_content[:3000] + ("..." if len(file_content) > 3000 else ""))

            if use_sse:
                # SSE模式
                _optimize_with_sse(file_content, target_position, target_industry)
            else:
                # 普通模式
                with st.spinner("AI正在优化简历..."):
                    model_id = None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref)
                    response = resume_service.optimize_resume_from_doc(
                        file_content, target_position, target_industry, model_id
                    )

                st.divider()
                st.subheader(f"✅ 优化结果 (模型: {response.model_used})")
                st.markdown(response.answer)


def _optimize_with_sse(file_content: str, target_position: str, target_industry: str):
    """通过SSE实时显示优化进度"""
    st.divider()
    st.subheader("📡 实时优化日志 (SSE)")

    log_container = st.empty()
    progress_bar = st.progress(0)
    result_container = st.empty()

    try:
        fp = f"http://localhost:{API_CONFIG['fastapi_port']}/sse/resume-generation"
        resp = requests.post(
            fp,
            json={
                "content": file_content,
                "target_position": target_position,
                "target_industry": target_industry,
            },
            stream=True,
            timeout=120,
        )

        log_lines = []
        final_result = ""

        for line in resp.iter_lines():
            if not line:
                continue
            line_str = line if isinstance(line, str) else line.decode()
            if line_str.startswith("event: "):
                event_type = line_str.split(": ", 1)[1] if ": " in line_str else ""
            elif line_str.startswith("data: "):
                data_str = line_str.split(": ", 1)[1]
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                progress = data.get("progress", 0)
                message = data.get("message", "")
                progress_bar.progress(min(progress / 100, 1.0))

                if event_type == "log":
                    log_lines.append(f"🔄 [{data.get('step','')}] {message}")
                elif event_type == "done":
                    log_lines.append(f"✅ {message}")
                    final_result = data.get("result", "")
                elif event_type == "error":
                    log_lines.append(f"❌ {message}")

                log_container.markdown("\n".join(log_lines))

        if final_result:
            result_container.markdown(final_result)

    except Exception as e:
        st.error(f"SSE连接失败: {e}。降级为普通模式...")
        response = resume_service.optimize_resume_from_doc(file_content, target_position, target_industry)
        st.markdown(response.answer)


def render_optimize_tab():
    st.subheader("✏️ 简历内容手动优化")

    col1, col2 = st.columns([2, 1])
    with col1:
        resume_content = st.text_area(
            "粘贴你的简历内容",
            height=300,
            placeholder="请粘贴你的简历文本内容...\n\n示例:\n教育背景: XX大学 计算机科学 本科 2025届\n实习经历: ...\n项目经历: ...\n技能: Python, Java, SQL...",
            key="resume_content",
        )
    with col2:
        target_position = st.text_input("目标岗位", placeholder="如: 后端开发工程师", key="re_target_pos")
        target_industry = st.text_input("目标行业", placeholder="如: 互联网/金融/制造业", key="re_target_ind")
        optimization_focus = st.multiselect(
            "优化重点",
            options=["格式优化", "内容润色", "关键词匹配", "STAR法则改写", "突出量化成果", "结构重组"],
            default=["内容润色", "关键词匹配", "STAR法则改写"],
            key="re_opt_focus",
        )
        model_pref = st.selectbox(
            "偏好模型",
            options=["模块默认", "DeepSeek 深度求索", "通义千问 (Qwen)", "豆包 (Doubao)", "Kimi 月之暗面"],
            index=0,
            key="re_model",
        )
        optimize_btn = st.button("🚀 开始优化", type="primary", use_container_width=True, key="re_opt_btn")

    if optimize_btn:
        if not resume_content.strip():
            st.error("请先粘贴简历内容")
            return

        with st.spinner("AI正在优化你的简历..."):
            req = ResumeRequest(
                original_content=resume_content,
                target_position=target_position,
                target_industry=target_industry,
                optimization_focus=optimization_focus if optimization_focus else None,
                model_preference=None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref),
            )
            response = resume_service.optimize_resume(req)

        st.divider()
        st.subheader(f"✅ 优化结果 (模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms)")
        st.markdown(response.answer)

        if response.suggestions:
            with st.expander("💡 追问建议"):
                for sug in response.suggestions:
                    st.caption(f"- {sug}")


def render_analyze_tab():
    st.subheader("📊 简历质量分析")

    resume_text = st.text_area("简历内容", height=250, placeholder="粘贴简历以进行分析评分...", key="analyze_resume")
    target_pos = st.text_input("目标岗位(可选)", key="analyze_position")

    if st.button("🔍 分析评分", type="primary"):
        if not resume_text.strip():
            st.error("请先粘贴简历内容")
            return
        with st.spinner("AI正在分析你的简历..."):
            response = resume_service.analyze_resume_strength(resume_text, target_pos)
        st.divider()
        st.subheader(f"📊 分析结果 (模型: {response.model_used})")
        st.markdown(response.answer)


def render_template_tab():
    st.subheader("📋 生成简历模板")

    col1, col2 = st.columns(2)
    with col1:
        major = st.text_input("专业", placeholder="如: 计算机科学", key="tmpl_major")
    with col2:
        industry = st.text_input("目标行业", placeholder="如: 互联网", key="tmpl_ind")

    if st.button("📄 生成模板", type="primary"):
        if not major.strip():
            st.error("请填写专业信息")
            return
        with st.spinner("生成中..."):
            response = resume_service.generate_resume_template(major, industry)
        st.divider()
        st.subheader(f"📋 简历模板 (模型: {response.model_used})")
        st.markdown(response.answer)
