"""
职业规划与求职页面 - 职业规划 + 行业分析 + 岗位匹配推荐 + 学习路径与资源
"""
import json
import streamlit as st

from models.schemas import CareerPlanRequest, PositionMatchRequest, LearningPathRequest
from services.career_service import career_service
from services.job_service import job_service

MODEL_NAME_MAP = {
    "DeepSeek 深度求索": "deepseek",
    "通义千问 (Qwen)": "qwen",
    "豆包 (Doubao)": "doubao",
    "Kimi 月之暗面": "kimi",
}


def render_career_page():
    st.title("📈 职业规划与求职")
    st.caption("个性化规划 · 行业分析 · 岗位匹配 · 学习资源")

    tab1, tab2, tab3, tab4 = st.tabs([
        "🎯 职业规划", "📊 行业分析", "🎯 岗位匹配推荐", "📚 学习路径与资源"
    ])

    with tab1:
        render_plan_tab()
    with tab2:
        render_industry_tab()
    with tab3:
        render_position_match_tab()
    with tab4:
        render_learning_path_tab()


# ==================== Tab 1: 职业规划 (保留) ====================

def render_plan_tab():
    st.subheader("🎯 个性化职业规划")

    col1, col2 = st.columns(2)
    with col1:
        major = st.text_input("专业", placeholder="如: 数据科学", key="cp_major")
        grade = st.selectbox(
            "年级",
            options=["大一", "大二", "大三", "大四", "研一", "研二", "研三"],
            index=2,
            key="cp_grade",
        )
        target_city = st.text_input("目标城市", placeholder="如: 上海", key="cp_city")
    with col2:
        interests = st.text_area("兴趣方向(一行一个)", height=80, placeholder="如:\n人工智能\n数据分析\n产品设计", key="cp_interests")
        skills = st.text_area("已有技能(一行一个)", height=80, placeholder="如:\nPython\nSQL\n机器学习基础", key="cp_skills")
        salary_expectation = st.text_input("期望薪资", placeholder="如: 15-20K", key="cp_salary")

    model_pref = st.selectbox(
        "模型偏好",
        options=["模块默认", "deepseek", "qwen", "doubao", "kimi"],
        index=0,
        key="cp_model",
    )

    if st.button("🎯 生成职业规划", type="primary", use_container_width=True):
        if not major.strip():
            st.error("请填写专业信息")
            return

        with st.spinner("生成个性化职业规划..."):
            req = CareerPlanRequest(
                major=major,
                grade=grade,
                interests=[i.strip() for i in interests.split("\n") if i.strip()],
                skills=[s.strip() for s in skills.split("\n") if s.strip()],
                target_city=target_city,
                salary_expectation=salary_expectation,
                model_preference=None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref),
            )
            response = career_service.generate_career_plan(req)

        st.divider()
        st.subheader("📋 你的职业发展规划")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)

        if response.sources:
            with st.expander("📎 参考来源"):
                for src in response.sources:
                    st.caption(f"- [{src.title}]({src.url})" if src.url else f"- {src.title}")


# ==================== Tab 2: 行业分析 (保留) ====================

def render_industry_tab():
    st.subheader("📊 行业深度分析")

    industry = st.text_input("行业名称", placeholder="如: 人工智能、新能源、金融科技", key="ia_industry")

    if st.button("📊 分析行业", type="primary", use_container_width=True):
        if not industry.strip():
            st.error("请填写行业名称")
            return

        with st.spinner(f"正在分析「{industry}」行业..."):
            response = career_service.analyze_industry(industry)

        st.divider()
        st.subheader(f"📊 {industry}行业分析报告")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")
        st.markdown(response.answer)

        if response.sources:
            with st.expander("📎 参考来源"):
                for src in response.sources:
                    st.caption(f"- [{src.title}]({src.url})" if src.url else f"- {src.title}")


# ==================== Tab 3: 岗位匹配推荐 (全新) ====================

def render_position_match_tab():
    st.subheader("🎯 岗位匹配推荐")
    st.caption("根据你的专业和技能，智能推荐最适合的就业岗位")

    col1, col2 = st.columns(2)
    with col1:
        major = st.text_input("专业", placeholder="如: 软件工程", key="pm_major")
        interests_text = st.text_area(
            "兴趣方向(一行一个)",
            height=80,
            placeholder="如:\n后端开发\n云计算\n人工智能",
            key="pm_interests",
        )
    with col2:
        skills_text = st.text_area(
            "技能(一行一个)",
            height=80,
            placeholder="如:\nJava\nSpring Boot\nMySQL\nGit",
            key="pm_skills",
        )
        expected_city = st.text_input("期望城市", placeholder="如: 深圳", key="pm_city")
        expected_salary = st.text_input("期望薪资", placeholder="如: 15-25K", key="pm_salary")

    model_pref = st.selectbox(
        "模型偏好",
        options=["模块默认", "deepseek", "qwen", "doubao", "kimi"],
        index=0,
        key="pm_model",
    )

    if st.button("🎯 开始匹配岗位", type="primary", use_container_width=True):
        if not major.strip():
            st.error("请填写专业信息")
            return

        with st.spinner("正在分析你的背景，匹配最佳岗位..."):
            req = PositionMatchRequest(
                major=major,
                skills=[s.strip() for s in skills_text.split("\n") if s.strip()],
                interests=[i.strip() for i in interests_text.split("\n") if i.strip()],
                expected_city=expected_city,
                expected_salary=expected_salary,
                model_preference=None if model_pref == "模块默认" else MODEL_NAME_MAP.get(model_pref, model_pref),
            )
            response = job_service.match_positions_by_major(req)

        # 保存到session供Tab4使用
        st.session_state.pm_response = response.answer
        st.session_state.pm_major = major
        st.session_state.pm_skills = [s.strip() for s in skills_text.split("\n") if s.strip()]

        # 解析岗位列表
        positions = _parse_positions(response.answer)

        st.divider()
        st.subheader(f"📋 推荐岗位 ({len(positions)}个)")
        st.caption(f"模型: {response.model_used} | 耗时: {response.response_time_ms:.0f}ms")

        if positions:
            # 岗位选择
            position_names = [p.get("position_name", f"岗位{i+1}") for i, p in enumerate(positions)]
            selected = st.radio(
                "👇 选择你感兴趣的目标岗位，点击后将自动跳转到「学习路径与资源」标签页",
                options=position_names,
                key="pm_selected_position",
            )

            # 展示岗位详情
            for i, pos in enumerate(positions):
                name = pos.get("position_name", f"岗位{i+1}")
                if name == selected:
                    with st.container():
                        st.markdown(f"### 🎯 {name}")
                        col_a, col_b = st.columns(2)
                        with col_a:
                            st.metric("匹配度", f"{pos.get('match_score', 0)}/10")
                        with col_b:
                            st.caption(f"**薪资参考:** {pos.get('salary_reference', '请查看详细分析')}")

                        st.markdown(f"**匹配理由:** {pos.get('match_reason', '')}")
                        st.markdown(f"**主要职责:** {pos.get('responsibilities', '')}")
                        st.markdown(f"**发展前景:** {pos.get('development_outlook', '')}")
                    st.divider()

            # 确认按钮 → 传递给Tab4
            if st.button("✅ 选择此岗位，查看学习路径", type="primary", use_container_width=True):
                st.session_state.selected_position = selected
                st.session_state.selected_position_confirmed = True
                st.success(f"已选择「{selected}」，请切换到「📚 学习路径与资源」标签页")
        else:
            st.info("未能解析出岗位列表，请查看完整分析结果:")
            st.markdown(response.answer)

    # 显示上次匹配的市场分析
    if "pm_response" in st.session_state and not positions:
        with st.expander("📊 完整分析报告"):
            st.markdown(st.session_state.pm_response)


def _parse_positions(response_text: str) -> list:
    """从LLM响应中解析岗位列表"""
    try:
        json_str = response_text
        if "```json" in response_text:
            start = response_text.find("```json") + 7
            end = response_text.find("```", start)
            if end > start:
                json_str = response_text[start:end].strip()

        data = json.loads(json_str)
        return data.get("positions", [])
    except (json.JSONDecodeError, AttributeError):
        return []


# ==================== Tab 4: 学习路径与资源 (全新 - 多Agent) ====================

def render_learning_path_tab():
    st.subheader("📚 学习路径与资源")
    st.caption("多Agent协作: 技术栈分析 → 联网搜索官网/项目/论文/课程 → 资料入库")

    # 获取从Tab3传递的岗位
    selected_position = st.session_state.get("selected_position", "")
    position_confirmed = st.session_state.get("selected_position_confirmed", False)

    if not position_confirmed or not selected_position:
        # 允许手动输入
        manual_position = st.text_input(
            "目标岗位",
            placeholder="如: Java后端开发工程师（或先在「岗位匹配推荐」中选择）",
            key="lp_manual_position",
        )
        if manual_position:
            selected_position = manual_position
            position_confirmed = True

    if not position_confirmed:
        st.info("👈 请先在「岗位匹配推荐」标签页选择目标岗位，或在上方手动输入")
        return

    st.markdown(f"**目标岗位:** 🎯 {selected_position}")

    major = st.session_state.get("pm_major", "")
    current_skills = st.session_state.get("pm_skills", [])

    # Step 1: 技术栈分析
    st.divider()
    st.markdown("### 🔬 Step 1: 技术栈分析")

    if st.button("🔬 分析技术栈", type="primary", use_container_width=True, key="lp_analyze"):
        with st.spinner("Agent 1 正在分析岗位技术栈..."):
            req = LearningPathRequest(
                position=selected_position,
                major=major,
                current_skills=current_skills,
            )
            response = job_service.analyze_tech_stack(req)

        st.session_state.lp_tech_response = response.answer

    if "lp_tech_response" in st.session_state:
        st.markdown(st.session_state.lp_tech_response)

        # 解析技术栈
        tech_items = _parse_tech_stack(st.session_state.lp_tech_response)
        if tech_items:
            st.markdown("#### 📊 技术栈总览")
            cols = st.columns(min(len(tech_items), 4))
            for i, tech in enumerate(tech_items[:12]):
                with cols[i % 4]:
                    priority_stars = "⭐" * tech.get("priority", 3)
                    st.markdown(f"""
                    <div style="border:1px solid #334155; border-radius:8px; padding:10px; margin:4px 0;">
                        <small style="color:#94a3b8;">{tech.get('category', '')}</small><br>
                        <strong>{tech.get('name', '')}</strong><br>
                        <span style="color:#f59e0b;">{priority_stars}</span>
                    </div>
                    """, unsafe_allow_html=True)

    # Step 2: 资源搜索
    st.divider()
    st.markdown("### 🌐 Step 2: 学习资源搜索（多Agent联网）")
    st.caption("并行搜索: 官方文档网站 + GitHub实战项目 + 学术论文 + 在线课程")

    col_run, col_info = st.columns([1, 3])
    with col_run:
        run_search = st.button("🌐 开始搜索学习资源", type="primary", use_container_width=True, key="lp_search")
    with col_info:
        if "lp_tech_response" not in st.session_state:
            st.warning("请先完成Step 1技术栈分析")

    if run_search:
        if "lp_tech_response" not in st.session_state:
            st.error("请先完成Step 1")
            return

        tech_items = _parse_tech_stack(st.session_state.lp_tech_response)
        if not tech_items:
            tech_items = [{"name": selected_position, "category": "通用", "priority": 5}]

        with st.spinner("多Agent并行搜索中... 搜索官网/项目/论文/课程资源..."):
            response = job_service.search_learning_resources(
                position=selected_position,
                tech_items=tech_items,
            )

        st.session_state.lp_resources_response = response.answer
        st.success("搜索完成！学习资料已自动存入知识库")

    if "lp_resources_response" in st.session_state:
        st.markdown(st.session_state.lp_resources_response)

        # 解析资源
        resources_data = _parse_resources(st.session_state.lp_resources_response)
        if resources_data:
            st.markdown("#### 📑 资源概览")
            for res in resources_data:
                tech_name = res.get("tech_name", "")
                with st.expander(f"📌 {tech_name} 学习资源"):
                    # 官方文档
                    official = res.get("official_sites", [])
                    if official:
                        st.markdown("**🏛️ 官方文档/学习网站**")
                        for site in official:
                            url = site.get("url", "")
                            title = site.get("title", "")
                            desc = site.get("description", "")
                            st.markdown(f"- [{title}]({url}) — {desc}" if url else f"- {title} — {desc}")

                    # 实战项目
                    projects = res.get("projects", [])
                    if projects:
                        st.markdown("**💻 实战项目**")
                        for proj in projects:
                            url = proj.get("url", "")
                            title = proj.get("title", "")
                            desc = proj.get("description", "")
                            st.markdown(f"- [{title}]({url}) — {desc}" if url else f"- {title} — {desc}")

                    # 论文
                    papers = res.get("papers", [])
                    if papers:
                        st.markdown("**📄 学术论文/技术文章**")
                        for paper in papers:
                            url = paper.get("url", "")
                            title = paper.get("title", "")
                            desc = paper.get("description", "")
                            st.markdown(f"- [{title}]({url}) — {desc}" if url else f"- {title} — {desc}")

                    # 课程
                    courses = res.get("courses", [])
                    if courses:
                        st.markdown("**🎓 在线课程**")
                        for course in courses:
                            url = course.get("url", "")
                            title = course.get("title", "")
                            desc = course.get("description", "")
                            st.markdown(f"- [{title}]({url}) — {desc}" if url else f"- {title} — {desc}")

        # 查看知识图谱按钮
        st.divider()
        if st.button("🔗 查看知识图谱", type="secondary", use_container_width=True, key="lp_view_graph"):
            st.session_state.kb_graph_position = selected_position
            st.session_state.current_page = "知识库"
            st.rerun()


def _parse_tech_stack(response_text: str) -> list:
    """解析技术栈JSON"""
    try:
        json_str = response_text
        if "```json" in response_text:
            start = response_text.find("```json") + 7
            end = response_text.find("```", start)
            if end > start:
                json_str = response_text[start:end].strip()
        data = json.loads(json_str)
        return data.get("tech_stack", [])
    except (json.JSONDecodeError, AttributeError):
        return []


def _parse_resources(response_text: str) -> list:
    """解析资源JSON"""
    try:
        json_str = response_text
        if "```json" in response_text:
            start = response_text.find("```json") + 7
            end = response_text.find("```", start)
            if end > start:
                json_str = response_text[start:end].strip()
        data = json.loads(json_str)
        return data.get("resources", [])
    except (json.JSONDecodeError, AttributeError):
        return []
