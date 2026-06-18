"""
求职匹配页面 - 智能岗位推荐、薪资查询、求职策略
"""
import streamlit as st

from models.schemas import JobMatchRequest
from services.job_service import job_service

MODEL_NAME_MAP = {
    "DeepSeek 深度求索": "deepseek",
    "通义千问 (Qwen)": "qwen",
    "豆包 (Doubao)": "doubao",
    "Kimi 月之暗面": "kimi",
}


def render_job_search_page():
    st.title("🔍 求职匹配与岗位搜索")
    st.caption("智能岗位推荐 · 薪资分析 · 求职策略 · 最新招聘")

    tab1, tab2, tab3, tab4 = st.tabs(["🎯 岗位匹配", "💰 薪资分析", "📋 求职攻略", "🌐 最新招聘"])

    with tab1:
        render_match_tab()

    with tab2:
        render_salary_tab()

    with tab3:
        render_application_tab()

    with tab4:
        render_latest_jobs_tab()


def render_match_tab():
    st.subheader("🎯 智能岗位匹配")

    col1, col2 = st.columns(2)
    with col1:
        major = st.text_input("专业", placeholder="如: 软件工程", key="jm_major")
        skills_text = st.text_area(
            "技能(一行一个)",
            height=120,
            placeholder="如:\nJava\nSpring Boot\nMySQL\nGit",
            key="jm_skills",
        )
    with col2:
        expected_city = st.text_input("期望城市", placeholder="如: 深圳", key="jm_city")
        expected_salary = st.text_input("期望薪资", placeholder="如: 15-25K", key="jm_salary")
        job_type = st.selectbox("工作类型", options=["全职", "实习", "不限"], key="jm_type")
        model_pref = st.selectbox(
            "模型偏好",
            options=["模块默认", "deepseek", "qwen", "doubao", "kimi"],
            index=0,
            key="jm_model",
            help="可在设置页面配置求职匹配模块的默认模型",
        )

    if st.button("🎯 匹配岗位", type="primary", use_container_width=True):
        if not major.strip():
            st.error("请填写专业信息")
            return

        with st.spinner("正在匹配适合你的岗位..."):
            req = JobMatchRequest(
                skills=[s.strip() for s in skills_text.split("\n") if s.strip()],
                major=major,
                expected_city=expected_city,
                expected_salary=expected_salary,
                job_type=job_type if job_type != "不限" else "全职",
                model_preference=None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref),
            )
            response = job_service.match_jobs(req)

        st.divider()
        st.subheader("🎯 岗位匹配结果")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)

        if response.sources:
            with st.expander("📎 参考来源"):
                for src in response.sources:
                    st.caption(f"- [{src.title}]({src.url})" if src.url else f"- {src.title}")


def render_salary_tab():
    st.subheader("💰 薪资水平分析")

    col1, col2, col3 = st.columns(3)
    with col1:
        position = st.text_input("岗位", placeholder="如: Java开发", key="sa_position")
    with col2:
        city = st.text_input("城市", placeholder="如: 北京", key="sa_city")
    with col3:
        experience = st.selectbox("经验水平", options=["应届生", "1-3年", "3-5年"], key="sa_exp")

    if st.button("💰 查询薪资", type="primary", use_container_width=True):
        if not position.strip():
            st.error("请填写岗位名称")
            return

        with st.spinner(f"查询{position}在{city or '一线城市'}的薪资..."):
            response = job_service.analyze_salary(position, city, experience)

        st.divider()
        st.subheader(f"💰 薪资分析: {position}")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)


def render_application_tab():
    st.subheader("📋 求职全攻略")

    col1, col2 = st.columns(2)
    with col1:
        company = st.text_input("目标公司", placeholder="如: 腾讯", key="app_company")
    with col2:
        app_position = st.text_input("目标岗位", placeholder="如: 产品运营", key="app_position")

    if st.button("📋 生成求职攻略", type="primary", use_container_width=True):
        if not company.strip() or not app_position.strip():
            st.error("请填写公司名称和目标岗位")
            return

        with st.spinner(f"生成{company}{app_position}求职攻略..."):
            response = job_service.prepare_application(company, app_position)

        st.divider()
        st.subheader(f"📋 {company} - {app_position} 求职攻略")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)


def render_latest_jobs_tab():
    st.subheader("🌐 最新招聘信息搜索")
    st.caption("通过大模型联网搜索获取最新招聘信息")

    col1, col2, col3 = st.columns(3)
    with col1:
        search_position = st.text_input("搜索岗位", placeholder="如: 前端开发实习", key="lj_position")
    with col2:
        search_city = st.text_input("城市", placeholder="如: 杭州", key="lj_city")
    with col3:
        result_count = st.slider("结果数量", 5, 30, 10, key="lj_count")

    if st.button("🌐 搜索最新招聘", type="primary", use_container_width=True):
        if not search_position.strip():
            st.error("请填写搜索岗位")
            return

        with st.spinner(f"正在搜索{search_position}的最新招聘信息..."):
            response = job_service.search_latest_jobs(search_position, search_city, result_count)

        st.divider()
        st.subheader(f"🌐 {search_position} 最新招聘")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)

        if response.sources:
            with st.expander("📎 信息来源"):
                for src in response.sources:
                    st.caption(f"- [{src.title}]({src.url})" if src.url else f"- {src.title}")
