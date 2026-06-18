"""
简历优化服务 v3.0
支持多文档格式解析(PDF/DOCX/TXT)、SSE实时日志推送、智能AI简历生成
"""
import asyncio
import time
import queue
from typing import Optional, AsyncIterator
from dataclasses import dataclass, field

from loguru import logger

from models.schemas import (
    ResumeRequest, AnswerResponse, QueryRequest,
    TaskType, KnowledgeSource,
)
from core.model_router import model_router
from core.rag_engine import rag_engine


@dataclass
class SSEEvent:
    """SSE 事件"""
    event: str
    data: str
    step: str = ""
    progress: int = 0


class ResumeService:
    """简历智能优化服务 v3.0"""

    RESUME_SYSTEM_PROMPT = """你是一位资深HR和简历优化专家。请根据以下原则优化简历:

1. **STAR法则**: 用 Situation(情境) → Task(任务) → Action(行动) → Result(结果) 描述项目经历
2. **量化成果**: 用具体数字展示成果(如"提升效率30%")
3. **关键词匹配**: 针对目标岗位JD嵌入相关关键词
4. **简洁有力**: 每条描述不超过2行，使用强力动词(主导/设计/优化/实现)
5. **突出亮点**: 将最有竞争力的经历放在最前面

请保持原有信息的真实性，只优化表达方式。"""

    def optimize_resume(self, req: ResumeRequest) -> AnswerResponse:
        """优化简历内容"""
        query_parts = [f"请优化以下简历内容，目标岗位: {req.target_position}"]
        if req.target_industry:
            query_parts.append(f"目标行业: {req.target_industry}")
        if req.optimization_focus:
            query_parts.append(f"优化重点: {', '.join(req.optimization_focus)}")
        query_parts.append(f"\n原始简历:\n{req.original_content}")
        query_parts.append("\n请提供优化后的完整简历，并说明主要改进点。")

        query = "\n".join(query_parts)
        query_request = QueryRequest(
            query=query,
            task_type=TaskType.RESUME_OPTIMIZE,
            model_preference=req.model_preference,
            use_rag=True,
        )

        # RAG增强: 检索目标岗位的相关要求
        if req.target_position:
            rag_query = f"{req.target_position} 岗位要求 招聘 JD"
            context_sources = rag_engine.retrieve(rag_query, top_k=3)
            if context_sources:
                rag_context = rag_engine.build_context_for_llm(rag_query, context_sources)
                query_request.query = f"{rag_context}\n\n{query_request.query}"
                query_request.context = {"rag_sources_count": len(context_sources)}

        response = model_router.route(query_request, module_name="resume")
        return response

    def optimize_resume_from_doc(
        self,
        file_content: str,
        target_position: str = "",
        target_industry: str = "",
        model_preference: Optional[str] = None,
    ) -> AnswerResponse:
        """从上传的文档内容优化简历"""
        req = ResumeRequest(
            original_content=file_content,
            target_position=target_position,
            target_industry=target_industry,
            optimization_focus=["内容润色", "关键词匹配", "STAR法则改写", "突出量化成果"],
            model_preference=model_preference,
        )
        return self.optimize_resume(req)

    def optimize_resume_stream(
        self,
        file_content: str,
        target_position: str = "",
        target_industry: str = "",
        model_preference: Optional[str] = None,
    ) -> tuple[AnswerResponse, list[SSEEvent]]:
        """
        带SSE事件的简历优化(生成步骤日志)
        返回 (AnswerResponse, SSE事件列表)
        """
        events: list[SSEEvent] = []

        def _log(step: str, message: str, progress: int):
            events.append(SSEEvent(event="log", data=message, step=step, progress=progress))
            logger.info(f"[简历优化] {step}: {message}")

        _log("start", "开始简历优化流程...", 0)

        # Step 1: 文档解析已完成(内容已传入)
        _log("parse", f"文档解析完成，共 {len(file_content)} 字符", 10)

        # Step 2: RAG检索
        _log("rag", f"检索目标岗位「{target_position}」相关要求...", 20)
        rag_context = ""
        if target_position:
            sources = rag_engine.retrieve(f"{target_position} 岗位要求 招聘 JD", top_k=3)
            if sources:
                rag_context = rag_engine.build_context_for_llm(f"{target_position} 岗位要求", sources)
                _log("rag", f"检索到 {len(sources)} 条相关知识", 30)
            else:
                _log("rag", "未检索到相关岗位知识，使用通用模板", 30)

        # Step 3: AI优化
        _log("ai", "AI正在优化简历内容...", 40)

        query = f"{rag_context}\n\n请优化以下简历内容，目标岗位: {target_position or '通用'}"
        if target_industry:
            query += f"\n目标行业: {target_industry}"
        query += f"\n\n原始简历:\n{file_content}"
        query += "\n\n请提供优化后的完整简历，并说明主要改进点。"

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.RESUME_OPTIMIZE,
            model_preference=model_preference,
            use_rag=True,
        )
        response = model_router.route(query_request, module_name="resume")
        _log("ai", f"AI优化完成 (模型: {response.model_used}, 耗时: {response.response_time_ms:.0f}ms)", 70)

        # Step 4: 关键词分析
        _log("analyze", "分析优化要点...", 85)

        _log("done", "简历优化完成！", 100)
        return response, events

    def analyze_resume_strength(self, resume_text: str, target_position: str = "") -> AnswerResponse:
        """分析简历亮点与不足"""
        query = f"""请分析以下简历的优缺点，针对"{target_position}"岗位:

{resume_text}

请从以下维度评分(1-10)并给出改进建议:
- 结构完整性
- 内容匹配度
- STAR法则运用
- 量化成果
- 语言表达
- 关键词优化"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.RESUME_OPTIMIZE,
            use_rag=True,
        )
        return model_router.route(query_request, module_name="resume")

    def generate_resume_template(self, major: str, target_industry: str = "") -> AnswerResponse:
        """生成简历模板"""
        query = f"请为{target_industry}行业的{major}专业应届生生成一份简历模板，包含各模块的建议内容和格式说明。"
        query_request = QueryRequest(
            query=query,
            task_type=TaskType.RESUME_OPTIMIZE,
            use_rag=True,
        )
        return model_router.route(query_request, module_name="resume")


resume_service = ResumeService()
