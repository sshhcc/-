"""
面试准备服务 v3.0
支持语音面试(STT→Agent→TTS)、面试题生成、回答评估
"""
import random
from typing import Optional, AsyncIterator
from loguru import logger

from models.schemas import (
    InterviewRequest, AnswerResponse, QueryRequest,
    TaskType,
)
from core.model_router import model_router
from core.rag_engine import rag_engine


class InterviewService:
    """面试准备智能服务 v3.0"""

    INTERVIEWER_PROMPTS = {
        "技术面": "你是一位资深技术面试官，擅长考察候选人的技术深度、问题解决能力和代码思维。",
        "HR面": "你是一位经验丰富的HR面试官，关注候选人的综合素质、职业规划和团队匹配度。",
        "群面": "你是一位群面主持人，设计无领导小组讨论题目，考察候选人的沟通协作能力。",
        "行为面试": "你是一位行为面试专家，通过STAR法则评估候选人的过往行为模式。",
    }

    def generate_questions(self, req: InterviewRequest) -> AnswerResponse:
        interviewer_prompt = self.INTERVIEWER_PROMPTS.get(
            req.interview_type, self.INTERVIEWER_PROMPTS["技术面"]
        )

        query = f"""请为以下面试场景生成{req.question_count}道面试题:

岗位: {req.position}
公司: {req.company or '通用'}
面试类型: {req.interview_type}
难度: {req.difficulty}

要求:
1. 每道题包含: 题目、考察点、答题思路、参考答案要点
2. 题目难度递进，从基础到进阶
3. 包含行为面试题和技术/专业题
4. 针对{req.difficulty}难度级别调整深度"""

        rag_query = f"{req.company} {req.position} 面试 面经"
        sources = rag_engine.retrieve(rag_query, top_k=3)

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.INTERVIEW_QUESTION,
            model_preference=req.model_preference,
            use_rag=True,
        )

        if sources:
            rag_context = rag_engine.build_context_for_llm(rag_query, sources)
            query_request.query = f"{rag_context}\n\n{query_request.query}"

        response = model_router.route(query_request, module_name="interview")
        return response

    def simulate_interview(self, position: str, interview_type: str = "技术面") -> AnswerResponse:
        interviewer_prompt = self.INTERVIEWER_PROMPTS.get(interview_type, self.INTERVIEWER_PROMPTS["技术面"])

        query = f"""{interviewer_prompt}

请模拟一次{interview_type}面试的开始阶段，岗位为{position}。

你需要:
1. 首先做面试官开场白
2. 提出3个核心面试问题
3. 对每个问题说明回答要点和评分标准
4. 最后提供面试表现改进建议

让学生可以自问自答练习。"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.INTERVIEW_QUESTION,
            use_rag=True,
        )
        return model_router.route(query_request, module_name="interview")

    def voice_interview_turn(
        self,
        position: str,
        interview_type: str,
        user_answer: str,
        conversation_history: list[dict] = None,
    ) -> AnswerResponse:
        """
        语音面试单轮对话
        - 接收用户的语音转文字回答
        - 返回面试官的下一个问题/评价
        """
        history_text = ""
        if conversation_history:
            history_text = "\n".join([
                f"{'面试官' if h['role'] == 'interviewer' else '候选人'}: {h['content']}"
                for h in conversation_history[-6:]  # 最近3轮
            ])

        interviewer_prompt = self.INTERVIEWER_PROMPTS.get(interview_type, self.INTERVIEWER_PROMPTS["技术面"])

        query = f"""{interviewer_prompt}

你正在进行一场{interview_type}的语音面试，岗位是{position}。

面试历史:
{history_text or '(面试刚开始)'}

候选人刚才的回答: {user_answer}

请作为面试官:
1. 对刚才的回答给出简短口头评价(1-2句)
2. 提出下一个面试问题(简短、口语化、适合语音交流)
3. 如果已问了3-4个问题，可以自然过渡到下一环节

注意: 语音面试的回答应该口语化、简短自然(不超过150字)，适合TTS朗读。"""

        query_request = QueryRequest(
            query=query,
            task_type=TaskType.INTERVIEW_QUESTION,
            use_rag=False,
        )
        return model_router.route(query_request, module_name="interview")

    def generate_voice_opening(self, position: str, interview_type: str) -> str:
        """生成语音面试开场白(适合TTS朗读)"""
        interviewer_prompt = self.INTERVIEWER_PROMPTS.get(interview_type, self.INTERVIEWER_PROMPTS["技术面"])
        query = f"""{interviewer_prompt}

请生成一段{interview_type}面试的开场白，岗位是{position}。
要求:
1. 口语化、自然流畅，适合语音朗读
2. 包含: 欢迎辞 + 面试流程简介 + 第一个问题
3. 总长度不超过200字
4. 语气专业但不生硬
5. 只返回开场白文本，不要任何解释或标记"""
        query_request = QueryRequest(
            query=query,
            task_type=TaskType.INTERVIEW_QUESTION,
            use_rag=False,
        )
        response = model_router.route(query_request, module_name="interview")
        return response.answer


interview_service = InterviewService()
