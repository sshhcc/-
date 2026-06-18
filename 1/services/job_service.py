"""
岗位匹配与学习路径服务 - 智能岗位推荐 + 技术栈分析 + 多Agent资源搜索
"""
import json
from typing import List
from loguru import logger

from models.schemas import (
    PositionMatchRequest, LearningPathRequest, AnswerResponse, QueryRequest,
    TaskType, PositionMatchResult, TechStackItem, LearningResource,
)
from core.model_router import model_router
from core.rag_engine import rag_engine
from core.web_search import web_search_engine


class JobService:
    """求职匹配与学习路径智能服务"""

    def match_positions_by_major(self, req: PositionMatchRequest) -> AnswerResponse:
        """根据专业推荐匹配岗位"""
        skills_text = "、".join(req.skills) if req.skills else "无特定技能"
        interests_text = "、".join(req.interests) if req.interests else "未指定"

        query = f"""请根据以下学生背景，推荐最适合的岗位:

【学生背景】
- 专业: {req.major}
- 已有技能: {skills_text}
- 兴趣方向: {interests_text}
- 期望城市: {req.expected_city or '不限'}
- 期望薪资: {req.expected_salary or '不限'}

请严格按以下JSON格式返回，不要包含其他内容:
```json
{{
  "positions": [
    {{
      "position_name": "岗位名称",
      "match_score": 8.5,
      "match_reason": "匹配原因说明",
      "responsibilities": "主要工作职责",
      "development_outlook": "发展前景分析",
      "salary_reference": "该岗位应届生薪资范围"
    }}
  ],
  "market_analysis": "整体就业市场分析"
}}
```
请推荐5-8个岗位，match_score范围1-10。确保推荐具体、符合该专业实际就业方向。"""

        rag_query = f"{req.major} 就业方向 校招岗位 应届生"
        sources = rag_engine.retrieve(rag_query, top_k=5)

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.JOB_MATCH,
            model_preference=req.model_preference,
            use_rag=True,
        )

        if sources:
            rag_context = rag_engine.build_context_for_llm(rag_query, sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"

        response = model_router.route(query_request, module_name="job_match")
        return response

    def analyze_tech_stack(self, req: LearningPathRequest) -> AnswerResponse:
        """分析岗位所需技术栈(Agent 1)"""
        skills_text = "、".join(req.current_skills) if req.current_skills else "无基础"

        query = f"""请深入分析「{req.position}」岗位所需的技术体系:

【学生背景】
- 专业: {req.major}
- 当前技能: {skills_text}

请按以下JSON格式返回该岗位的完整技术栈:
```json
{{
  "tech_stack": [
    {{
      "category": "技术类别(如: 编程语言/框架与库/数据库/开发工具/理论基础/软技能)",
      "name": "具体技术名称",
      "priority": 5,
      "description": "为什么需要学这个以及学到什么程度"
    }}
  ],
  "learning_roadmap": "按阶段排列的学习路线说明(基础→进阶→实战)",
  "estimated_time": "预计学习总时长(如: 3-6个月)"
}}
```
priority范围1-5(5=最高优先级)。技术栈要全面且具体，覆盖该岗位真实需求。"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.JOB_MATCH,
            model_preference=req.model_preference,
            use_rag=True,
        )

        rag_query = f"{req.position} 技能要求 技术栈 学习路径"
        sources = rag_engine.retrieve(rag_query, top_k=3)
        if sources:
            rag_context = rag_engine.build_context_for_llm(rag_query, sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"

        response = model_router.route(query_request, module_name="job_match")
        return response

    def search_learning_resources(
        self, position: str, tech_items: List[dict], model_preference: str = None
    ) -> AnswerResponse:
        """多Agent协作搜索学习资源: 官网/项目/论文/课程"""

        tech_names = [t.get("name", "") for t in tech_items[:8]]
        tech_list = "、".join(tech_names)

        query = f"""请为「{position}」岗位搜索学习资源。需要掌握的技术: {tech_list}

请使用联网搜索能力，为每项技术找到以下4类资源:

1. **官方文档/学习网站** (官网URL、官方教程)
2. **实战项目** (GitHub项目名、动手实践项目)
3. **学术论文/技术文章** (arXiv论文标题、知名技术文章)
4. **在线课程** (知名平台课程名称)

请按以下JSON格式返回:
```json
{{
  "resources": [
    {{
      "tech_name": "技术名称",
      "official_sites": [{{"title": "官网名称", "url": "https://...", "description": "说明"}}],
      "projects": [{{"title": "项目名称", "url": "https://github.com/...", "description": "项目简介"}}],
      "papers": [{{"title": "论文/文章标题", "url": "https://...", "description": "主要内容"}}],
      "courses": [{{"title": "课程名称", "url": "https://...", "description": "课程简介"}}]
    }}
  ],
  "recommended_learning_order": "建议的学习顺序说明"
}}
```

要求:
- 每个类型给出2-4个真实可查的资源
- URL确保是真实网站地址
- 项目推荐优先GitHub上的优质开源项目
- 论文推荐包括arXiv、顶会论文
- 课程来自Coursera、Udemy、B站、慕课网等知名平台"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.JOB_MATCH,
            model_preference=model_preference,
            use_rag=True,
            use_search=True,
        )
        response = model_router.route(query_request, module_name="job_match")

        # 搜索结果自动存入知识库
        self._store_learning_materials(position, response.answer)

        return response

    def _store_learning_materials(self, position: str, content: str):
        """将学习资料存入知识库"""
        try:
            from data.knowledge_base import knowledge_base
            # 提取JSON内容
            json_str = content
            if "```json" in content:
                start = content.find("```json") + 7
                end = content.find("```", start)
                if end > start:
                    json_str = content[start:end].strip()

            data = json.loads(json_str)
            resources = data.get("resources", [])

            for res in resources:
                tech_name = res.get("tech_name", "")
                for site in res.get("official_sites", []):
                    knowledge_base.store_learning_material(
                        position=position,
                        tech_name=tech_name,
                        resource_type="official",
                        title=site.get("title", ""),
                        url=site.get("url", ""),
                        description=site.get("description", ""),
                    )
                for proj in res.get("projects", []):
                    knowledge_base.store_learning_material(
                        position=position,
                        tech_name=tech_name,
                        resource_type="project",
                        title=proj.get("title", ""),
                        url=proj.get("url", ""),
                        description=proj.get("description", ""),
                    )
                for paper in res.get("papers", []):
                    knowledge_base.store_learning_material(
                        position=position,
                        tech_name=tech_name,
                        resource_type="paper",
                        title=paper.get("title", ""),
                        url=paper.get("url", ""),
                        description=paper.get("description", ""),
                    )
                for course in res.get("courses", []):
                    knowledge_base.store_learning_material(
                        position=position,
                        tech_name=tech_name,
                        resource_type="course",
                        title=course.get("title", ""),
                        url=course.get("url", ""),
                        description=course.get("description", ""),
                    )

            logger.info(f"学习资料已存入知识库: {position}, {len(resources)} 项技术")
        except Exception as e:
            logger.warning(f"存储学习资料失败: {e}")

    # ========== 保留的原有方法 ==========

    def match_jobs(self, req) -> AnswerResponse:
        """兼容旧接口"""
        from models.schemas import JobMatchRequest
        pos_req = PositionMatchRequest(
            major=req.major,
            skills=req.skills,
            expected_city=req.expected_city,
            expected_salary=req.expected_salary,
            model_preference=req.model_preference,
        )
        return self.match_positions_by_major(pos_req)

    def search_latest_jobs(self, position: str, city: str = "", count: int = 10) -> AnswerResponse:
        """搜索最新招聘信息"""
        query = f"请搜索{position}岗位在{city or '全国'}的最新校招/实习招聘信息，包括企业名称、岗位要求、薪资范围、投递方式等，请提供{count}条有效信息。"
        query_request = QueryRequest(
            query=query,
            task_type=TaskType.JOB_MATCH,
            use_rag=True,
            use_search=True,
        )
        return model_router.route(query_request, module_name="job_match")

    def analyze_salary(self, position: str, city: str = "", experience: str = "应届生") -> AnswerResponse:
        """薪资水平分析"""
        city_text = city if city else "一线城市"
        query = f"""请分析{position}岗位在{city_text}的薪资水平:
目标人群: {experience}
请提供: 薪资范围/不同规模企业差异/薪资构成/影响因素/谈判技巧/行业趋势"""
        sources = rag_engine.retrieve(f"{position} 薪资 {city_text} {experience}", top_k=3)
        query_request = QueryRequest(query=query, task_type=TaskType.SALARY_QUERY, use_rag=True)
        if sources:
            rag_context = rag_engine.build_context_for_llm(f"{position} 薪资", sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"
        return model_router.route(query_request, module_name="job_match")

    def prepare_application(self, company: str, position: str) -> AnswerResponse:
        """求职准备全攻略"""
        query = f"""请为投递{company}的{position}岗位提供全面准备建议:
1. 公司背景速览 2. 岗位JD深度解读 3. 简历定制建议 4. 面试准备重点 5. 竞争力分析 6. 投递时机和渠道建议"""
        sources = rag_engine.retrieve(f"{company} {position} 面试 招聘", top_k=3)
        query_request = QueryRequest(query=query, task_type=TaskType.JOB_MATCH, use_rag=True)
        if sources:
            rag_context = rag_engine.build_context_for_llm(f"{company} {position}", sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"
        return model_router.route(query_request, module_name="job_match")


job_service = JobService()
