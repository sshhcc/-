"""
职业规划服务 - 基于学生背景的个性化职业发展建议
"""
from typing import List
from loguru import logger

from models.schemas import (
    CareerPlanRequest, AnswerResponse, QueryRequest,
    TaskType,
)
from core.model_router import model_router
from core.rag_engine import rag_engine


class CareerService:
    """职业规划智能服务"""

    def generate_career_plan(self, req: CareerPlanRequest) -> AnswerResponse:
        """生成个性化职业规划"""

        skills_text = "、".join(req.skills) if req.skills else "待评估"
        interests_text = "、".join(req.interests) if req.interests else "待发掘"

        query = f"""请为以下学生制定详细的职业发展规划:

【基本信息】
- 专业: {req.major}
- 年级: {req.grade}
- 已掌握技能: {skills_text}
- 兴趣方向: {interests_text}
- 目标城市: {req.target_city or '不限'}
- 期望薪资: {req.salary_expectation or '不限'}

请提供以下内容的职业规划:

1. **行业方向建议** (推荐3-5个适合的行业/岗位方向，说明匹配理由)
2. **技能提升路线图** (按时间线列出需要补充的技能和证书)
3. **大学期间规划** (各年级/学期的重点任务)
4. **求职时间线** (实习、秋招、春招的关键时间节点)
5. **长期发展路径** (3-5年职业发展可能路径)
6. **风险与备选方案** (潜在挑战和应对策略)

请确保建议具体、可执行，适合当前年级阶段。"""

        # RAG增强: 检索行业趋势
        rag_query = f"{req.major} 就业方向 行业趋势 应届生"
        sources = rag_engine.retrieve(rag_query, top_k=3)

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.CAREER_PLAN,
            model_preference=req.model_preference,
            use_rag=True,
        )

        if sources:
            rag_context = rag_engine.build_context_for_llm(rag_query, sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"

        response = model_router.route(query_request, module_name="career")
        return response

    def analyze_industry(self, industry: str) -> AnswerResponse:
        """行业深度分析"""
        query = f"""请对「{industry}」行业进行全面分析，包括:

1. 行业概况与发展阶段
2. 市场规模与增长趋势
3. 主要企业与竞争格局
4. 应届生岗位类型与要求
5. 薪资水平与发展空间
6. 入行建议与准备
7. 行业风险与挑战"""

        # RAG增强检索行业报告
        sources = rag_engine.retrieve(f"{industry} 行业分析 市场报告 薪资", top_k=5)

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.INDUSTRY_ANALYSIS,
            use_rag=True,
        )

        if sources:
            rag_context = rag_engine.build_context_for_llm(f"{industry} 行业分析", sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"

        response = model_router.route(query_request, module_name="career")
        return response

    def compare_careers(self, options: List[str]) -> AnswerResponse:
        """比较不同职业方向"""
        options_text = "\n".join([f"{i+1}. {opt}" for i, opt in enumerate(options)])
        query = f"""请比较以下职业方向，从发展前景、薪资水平、工作压力、入行门槛、技能要求等维度进行对比分析:

{options_text}

请给出综合评分和建议排序。"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.CAREER_PLAN,
            use_rag=True,
        )
        return model_router.route(query_request, module_name="career")

    def skill_gap_analysis(self, target_position: str, current_skills: List[str]) -> AnswerResponse:
        """技能差距分析"""
        skills_text = "、".join(current_skills)
        query = f"""目标岗位: {target_position}
当前技能: {skills_text}

请分析:
1. 该岗位的核心技能要求
2. 当前技能与目标的差距
3. 如何弥补这些差距(学习资源、项目实践建议)
4. 预计需要多长时间准备"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.CAREER_PLAN,
            use_rag=True,
        )
        return model_router.route(query_request, module_name="career")


career_service = CareerService()
