"""
知识库管理页面 - 知识搜索 + 知识列表 + 知识图谱 + 学习资料管理
"""
import streamlit as st
import pandas as pd

from data.knowledge_base import knowledge_base
from core.rag_engine import rag_engine
from core.web_search import web_search_engine


def render_knowledge_page():
    st.title("📚 知识库管理")
    st.caption("浏览知识条目 · 语义搜索 · 知识图谱 · 学习资料库")

    tab1, tab2, tab3, tab4 = st.tabs([
        "🔍 知识搜索", "📋 知识列表", "🔗 知识图谱", "📖 学习资料库"
    ])

    with tab1:
        render_search_tab()

    with tab2:
        render_list_tab()

    with tab3:
        render_graph_tab()

    with tab4:
        render_learning_materials_tab()


# ==================== Tab 1: 知识搜索 (增强) ====================

def render_search_tab():
    st.subheader("🔍 知识库语义搜索")

    # 初始化session state
    if "kb_search_results" not in st.session_state:
        st.session_state.kb_search_results = None
    if "kb_search_no_results" not in st.session_state:
        st.session_state.kb_search_no_results = False
    if "kb_last_query" not in st.session_state:
        st.session_state.kb_last_query = ""
    if "kb_web_search_triggered" not in st.session_state:
        st.session_state.kb_web_search_triggered = False

    col1, col2 = st.columns([3, 1])
    with col1:
        search_query = st.text_input(
            "搜索知识库",
            placeholder="如: 产品经理岗位要求、前端开发面试题、金融行业薪资...",
            key="kb_search",
        )
    with col2:
        source_filter = st.selectbox(
            "来源筛选",
            options=["全部", "学习资料", "官方文档", "实战项目", "论文", "课程", "手动添加", "招聘信息"],
            key="kb_filter",
        )

    top_k = st.slider("返回结果数", 3, 20, 10, key="kb_topk")

    col_btn, col_info = st.columns([1, 3])
    with col_btn:
        search_clicked = st.button("🔍 搜索", type="primary", use_container_width=True)
    with col_info:
        st.caption("未命中时将显示联网搜索入口，结果自动入库")

    # --- 处理知识库搜索 ---
    if search_clicked and search_query.strip():
        st.session_state.kb_last_query = search_query
        with st.spinner("搜索中..."):
            results = knowledge_base.search_knowledge(search_query, top_k=top_k)

        if source_filter != "全部":
            filter_map = {
                "学习资料": "learning_resource",
                "官方文档": "official",
                "实战项目": "project",
                "论文": "paper",
                "课程": "course",
                "手动添加": "manual",
                "招聘信息": "job_posting",
            }
            results = [r for r in results if _check_source_type(r, filter_map.get(source_filter, ""))]

        st.session_state.kb_search_results = results
        st.session_state.kb_search_no_results = (len(results) == 0)
        st.session_state.kb_web_search_triggered = False

    # --- 显示搜索结果 ---
    if st.session_state.kb_search_results is not None:
        results = st.session_state.kb_search_results
        if results:
            st.success(f"找到 {len(results)} 条相关知识")

            for i, result in enumerate(results):
                with st.container():
                    st.markdown(f"### {i+1}. {result['title']}")
                    col_r1, col_r2 = st.columns([3, 1])
                    with col_r1:
                        if result.get("url"):
                            st.caption(f"📎 [{result['url'][:80]}]({result['url']})")
                    with col_r2:
                        st.caption(f"相关度: {result['relevance']:.2%}")

                    st.markdown(result.get("snippet", "无内容"))
                    if result.get("collected_at"):
                        st.caption(f"采集时间: {result['collected_at'][:19]}")
                    st.divider()
        else:
            st.warning("知识库中未找到相关内容")

    # --- 联网搜索入口（独立于搜索按钮状态） ---
    if st.session_state.kb_search_no_results and st.session_state.kb_last_query:
        st.divider()
        st.markdown("### 🌐 联网搜索 (Agent + RAG 管线)")
        st.caption("DuckDuckGo 真实搜索 → Jina Reader/trafilatura 正文提取 → LLM 总结 → ChromaDB 入库")

        col_btn, col_stats = st.columns([1, 2])
        with col_btn:
            web_search_clicked = st.button(
                "🌐 联网搜索并存入知识库", type="primary", use_container_width=True,
                key="kb_web_search",
            )
        with col_stats:
            try:
                stats = web_search_engine.get_stats()
                st.caption(f"搜索次数: {stats['search_count']} | RAG缓存命中率: {stats['rag_cache_hit_rate']:.0%}")
            except Exception:
                pass

        if web_search_clicked or st.session_state.kb_web_search_triggered:
            st.session_state.kb_web_search_triggered = True
            query = st.session_state.kb_last_query
            progress = st.progress(0, text="正在 DuckDuckGo 搜索...")

            with st.spinner(f"Agent+RAG 管线搜索中: 「{query}」"):
                try:
                    progress.progress(30, text="Step 1/4: DuckDuckGo 搜索 + 正文提取...")
                    web_results = web_search_engine.search_with_llm([query], max_results=10)

                    if web_results:
                        progress.progress(50, text="Step 2/4: 处理搜索结果...")
                        stored = 0
                        cache_hits = 0

                        for wr in web_results:
                            if wr.get("from_cache"):
                                cache_hits += 1
                                continue  # RAG 缓存的已存在, 不需重复存储

                            progress.progress(60, text=f"Step 3/4: 存入 ChromaDB...")
                            success = knowledge_base.add_manual_entry(
                                title=wr.get("title", ""),
                                content=wr.get("full_content") or wr.get("content", ""),
                                url=wr.get("url", ""),
                                keywords=",".join(wr.get("keywords", [query])),
                            )
                            if success:
                                stored += 1

                        progress.progress(100, text="Step 4/4: 完成!")

                        # 显示搜索统计
                        extract_methods = set(
                            r.get("extract_method", "none")
                            for r in web_results if not r.get("from_cache")
                        )
                        methods_str = ", ".join(m for m in extract_methods if m != "none")

                        if cache_hits > 0:
                            st.info(f"🔍 搜索完成: RAG缓存命中 {cache_hits} 条, 新增 {stored} 条入库 | 提取方式: {methods_str or '直接摘要'}")
                        else:
                            st.success(f"🔍 搜索完成: 新增 {stored} 条知识入库 | 提取方式: {methods_str or '直接摘要'}")

                        # 显示搜索结果预览
                        with st.expander("📋 查看搜索到的内容", expanded=True):
                            for i, wr in enumerate(web_results[:8]):
                                from_cache = wr.get("from_cache", False)
                                badge = "💾 缓存" if from_cache else "🌐 实时"
                                extract_method = wr.get("extract_method", "")
                                method_badge = f" ({extract_method})" if extract_method and extract_method != "none" else ""

                                st.markdown(f"**{i+1}. [{badge}{method_badge}] {wr.get('title', '无标题')}**")
                                if wr.get("url"):
                                    st.caption(f"📎 [{wr['url'][:100]}]({wr['url']})")

                                content_preview = wr.get("full_content") or wr.get("content") or wr.get("snippet", "")
                                st.markdown(content_preview[:400])
                                if len(content_preview) > 400:
                                    st.caption(f"... (共 {len(content_preview)} 字)")
                                st.divider()

                        # 清除状态
                        st.session_state.kb_search_results = None
                        st.session_state.kb_search_no_results = False
                        st.session_state.kb_last_query = ""
                        st.session_state.kb_web_search_triggered = False
                        st.rerun()
                    else:
                        st.info("联网搜索未返回结果，请尝试其他关键词。\n\n可能原因: 1) 网络连接问题 2) TAVILY_API_KEY 未设置 3) ddgs 库未安装")
                        st.session_state.kb_web_search_triggered = False
                except Exception as e:
                    st.error(f"搜索管线异常: {str(e)}")
                    st.session_state.kb_web_search_triggered = False


def _check_source_type(result: dict, filter_type: str) -> bool:
    """检查知识条目的来源类型"""
    if not filter_type:
        return True
    result_id = result.get("id", "")
    url = result.get("url", "")
    if filter_type == "manual" and "manual" in result_id:
        return True
    if filter_type == "learning_resource" and "learn_" in result_id:
        return True
    return False


# ==================== Tab 2: 知识列表 (保留+增强) ====================

def render_list_tab():
    st.subheader("📋 知识库条目列表")

    page_size = 20
    if "kb_page" not in st.session_state:
        st.session_state.kb_page = 0

    all_sources = knowledge_base.get_all_sources(limit=500)

    if not all_sources:
        st.info("知识库为空。请先执行数据采集、搜索学习资源或手动添加知识条目。")
        return

    total_pages = max(1, (len(all_sources) + page_size - 1) // page_size)
    page = st.session_state.kb_page

    col1, col2, col3 = st.columns([1, 2, 1])
    with col1:
        if st.button("⬅️ 上一页", disabled=page == 0):
            st.session_state.kb_page = max(0, page - 1)
            st.rerun()
    with col2:
        st.caption(f"第 {page + 1} / {total_pages} 页，共 {len(all_sources)} 条")
    with col3:
        if st.button("下一页 ➡️", disabled=page >= total_pages - 1):
            st.session_state.kb_page = min(total_pages - 1, page + 1)
            st.rerun()

    start = page * page_size
    end = start + page_size
    page_sources = all_sources[start:end]

    for i, src in enumerate(page_sources):
        source_type = src.get("source_type", "")
        type_badge = {
            "learning_resource": "📖",
            "manual": "✏️",
            "job_posting": "💼",
            "salary_info": "💰",
            "interview_tips": "💬",
            "industry_report": "📊",
        }.get(source_type, "📄")

        with st.expander(f"{start + i + 1}. {type_badge} {src['title'][:80]}"):
            col1, col2 = st.columns([4, 1])
            with col1:
                if src.get("url"):
                    st.caption(f"📎 来源: [{src['url'][:80]}]({src['url']})")
                if src.get("keywords"):
                    st.caption(f"🏷️ 关键词: {src['keywords']}")
                if src.get("collected_at"):
                    st.caption(f"🕐 采集时间: {src['collected_at'][:19]}")
                if source_type:
                    st.caption(f"📂 类型: {source_type}")
                st.markdown(src.get("content_preview", "无内容预览"))
            with col2:
                if st.button("🗑️ 删除", key=f"del_{src['id']}", use_container_width=True):
                    knowledge_base.delete_entry(src["id"])
                    st.success("已删除")
                    st.rerun()


# ==================== Tab 3: 知识图谱 (全新) ====================

def render_graph_tab():
    st.subheader("🔗 知识图谱")
    st.caption("可视化展示岗位、技术栈与学习资源之间的关联关系")

    # 获取所有有学习资料的岗位
    all_materials = knowledge_base.get_learning_materials()
    positions = list(all_materials.keys())

    # 也支持从session获取
    graph_position = st.session_state.get("kb_graph_position", "")

    col1, col2 = st.columns([3, 1])
    with col1:
        graph_position = st.selectbox(
            "选择岗位查看知识图谱",
            options=["全部岗位"] + positions,
            index=0 if not graph_position else (positions.index(graph_position) + 1 if graph_position in positions else 0),
            key="kb_graph_pos",
        )
    with col2:
        if graph_position == "全部岗位":
            actual_pos = None
        else:
            actual_pos = graph_position
        st.caption(f"包含节点: 岗位→技术→资源类型→具体资源")

    if not positions:
        st.info("暂无学习资料数据。请先在「职业规划与求职 → 学习路径与资源」中搜索学习资源。")
        return

    if st.button("🔗 生成知识图谱", type="primary", use_container_width=True):
        with st.spinner("正在构建知识图谱..."):
            graph_html = knowledge_base.get_knowledge_graph_html(actual_pos)

        st.components.v1.html(graph_html, height=650, scrolling=True)

        # 图例
        st.divider()
        st.caption("**图例:** 🔵 岗位节点 | 🟣 技术节点 | 🟢 官方文档 | 🟠 实战项目 | 🔴 学术论文 | 🟣 在线课程 | ⚪ 具体资源")

    st.divider()
    st.markdown("#### 📊 学习资料统计")
    if positions:
        stats_data = []
        for pos in positions:
            materials = all_materials.get(pos, [])
            official = sum(1 for m in materials if m.get("resource_type") == "official")
            project = sum(1 for m in materials if m.get("resource_type") == "project")
            paper = sum(1 for m in materials if m.get("resource_type") == "paper")
            course = sum(1 for m in materials if m.get("resource_type") == "course")
            stats_data.append({
                "岗位": pos,
                "官方文档": official,
                "实战项目": project,
                "论文": paper,
                "课程": course,
                "总计": len(materials),
            })

        if stats_data:
            df = pd.DataFrame(stats_data)
            st.dataframe(df, use_container_width=True, hide_index=True)

            # 柱状图
            chart_data = pd.DataFrame({
                "岗位": [s["岗位"] for s in stats_data],
                "官方文档": [s["官方文档"] for s in stats_data],
                "实战项目": [s["实战项目"] for s in stats_data],
                "论文": [s["论文"] for s in stats_data],
                "课程": [s["课程"] for s in stats_data],
            })
            st.bar_chart(chart_data.set_index("岗位"))


# ==================== Tab 4: 学习资料库 (全新) ====================

def render_learning_materials_tab():
    st.subheader("📖 学习资料库")
    st.caption("从岗位匹配模块整合的学习资料，按岗位和技术分类展示")

    all_materials = knowledge_base.get_learning_materials()
    positions = list(all_materials.keys())

    if not positions:
        st.info("暂无学习资料。请先在「职业规划与求职 → 学习路径与资源」中为目标岗位搜索学习资源。")
        st.markdown("""
        **使用步骤:**
        1. 前往「职业规划与求职」→「岗位匹配推荐」选择岗位
        2. 切换到「学习路径与资源」→ 点「搜索学习资源」
        3. 资源会自动存入此知识库，下次可直接查阅
        """)
        return

    # 筛选
    col1, col2, col3 = st.columns(3)
    with col1:
        filter_position = st.selectbox(
            "选择岗位",
            options=["全部"] + positions,
            key="lm_filter_pos",
        )
    with col2:
        filter_type = st.selectbox(
            "资源类型",
            options=["全部", "官方文档", "实战项目", "论文", "课程"],
            key="lm_filter_type",
        )
    with col3:
        filter_tech = st.text_input("搜索技术名称", placeholder="如: Python", key="lm_filter_tech")

    type_map = {
        "官方文档": "official",
        "实战项目": "project",
        "论文": "paper",
        "课程": "course",
    }

    # 查询
    results = knowledge_base.search_learning_materials(
        position="" if filter_position == "全部" else filter_position,
        tech_name=filter_tech,
        resource_type="" if filter_type == "全部" else type_map.get(filter_type, ""),
    )

    if results:
        st.success(f"共 {len(results)} 条学习资料")

        # 按岗位分组
        grouped = {}
        for item in results:
            pos = item.get("position", "其他")
            if pos not in grouped:
                grouped[pos] = []
            grouped[pos].append(item)

        for pos, items in grouped.items():
            st.markdown(f"### 🎯 {pos} ({len(items)}条)")
            # 按技术再分组
            tech_groups = {}
            for item in items:
                tn = item.get("tech_name", "综合")
                if tn not in tech_groups:
                    tech_groups[tn] = {"official": [], "project": [], "paper": [], "course": []}
                rt = item.get("resource_type", "official")
                tech_groups[tn][rt].append(item)

            for tech_name, resources in tech_groups.items():
                has_resources = any(resources.values())
                if has_resources:
                    with st.expander(f"📌 {tech_name}"):
                        for rt_key, rt_label, icon in [
                            ("official", "官方文档/网站", "🏛️"),
                            ("project", "实战项目", "💻"),
                            ("paper", "学术论文", "📄"),
                            ("course", "在线课程", "🎓"),
                        ]:
                            res_list = resources.get(rt_key, [])
                            if res_list:
                                st.markdown(f"**{icon} {rt_label}**")
                                for res in res_list:
                                    url = res.get("url", "")
                                    title = res.get("title", "无标题")
                                    desc = res.get("description", "")
                                    line = f"- [{title}]({url}) — {desc}" if url else f"- {title} — {desc}"
                                    st.markdown(line)
    else:
        st.info("没有匹配的学习资料，请调整筛选条件")

    # 导出功能
    st.divider()
    col_exp, _ = st.columns([1, 3])
    with col_exp:
        if st.button("📥 导出学习资料(JSON)", use_container_width=True, key="lm_export"):
            export_path = knowledge_base.export_knowledge("json")
            st.success(f"已导出到: {export_path}")
