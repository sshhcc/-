"""
多模型智能路由 v3.0 - 集成 LLMProvider 统一抽象层
支持每模块独立模型配置、流式/阻塞自动降级、故障转移链
"""
import time
import threading
from typing import Optional, Any, Iterator, AsyncIterator
from collections import defaultdict

from loguru import logger

from config import MODEL_CONFIGS, MODULE_MODEL_CONFIG
from core.llm_provider import (
    LLMProvider, LLMResponse, Message, MessageRole, ToolCall,
    create_provider, get_provider_for_module, get_cached_provider,
    PROVIDER_CLASSES,
)
from models.schemas import QueryRequest, AnswerResponse, ModelInfo, TaskType, KnowledgeSource


class ModelRouter:
    """多模型路由器 v3.0"""

    def __init__(self):
        self.model_stats = defaultdict(lambda: {
            "total_calls": 0,
            "total_time_ms": 0.0,
            "success_count": 0,
            "fail_count": 0,
        })
        self._lock = threading.Lock()
        self._agent_graph = None  # 延迟初始化 LangGraph

    def _get_agent_graph(self):
        """延迟加载 Agent 图"""
        if self._agent_graph is None:
            try:
                from core.agent_graph import get_agent_graph
                self._agent_graph = get_agent_graph()
            except Exception as e:
                logger.warning(f"Agent图初始化失败(使用直接调用模式): {e}")
        return self._agent_graph

    def get_available_models(self) -> list[ModelInfo]:
        models = []
        for model_id, config in MODEL_CONFIGS.items():
            api_key = self._get_api_key(config)
            stats = self.model_stats[model_id]
            total = stats["total_calls"] or 1
            models.append(ModelInfo(
                model_id=model_id,
                provider=config["provider"],
                model_name=config["model_name"],
                strengths=config["strengths"],
                is_available=bool(api_key),
                avg_response_time_ms=stats["total_time_ms"] / total,
                success_rate=stats["success_count"] / total if total > 0 else 1.0,
            ))
        return models

    def get_module_models(self, module_name: str) -> list[str]:
        """获取某模块可选模型列表"""
        return MODULE_MODEL_CONFIG.get(module_name, {}).get("available", ["deepseek"])

    def get_module_default_model(self, module_name: str) -> str:
        """获取某模块默认模型"""
        return MODULE_MODEL_CONFIG.get(module_name, {}).get("default", "deepseek")

    def route(
        self,
        request: QueryRequest,
        module_name: str = "general_chat",
        use_agent: bool = False,
    ) -> AnswerResponse:
        """
        核心路由方法
        支持: 指定模型 / 模块默认模型 / Agent图 / 故障转移
        """
        task_type = request.task_type or self._classify_task(request.query)
        model_id = request.model_preference or self.get_module_default_model(module_name)

        if model_id not in MODEL_CONFIGS:
            model_id = "deepseek"

        config = MODEL_CONFIGS[model_id]
        provider = get_cached_provider(model_id, config)
        if not provider:
            return self._fallback_response(request.query, task_type, model_id)

        # 尝试 Agent 图执行
        if use_agent:
            graph = self._get_agent_graph()
            if graph:
                try:
                    return self._run_agent(graph, request, module_name, model_id)
                except Exception as e:
                    logger.warning(f"Agent执行失败({e}), 降级为直接调用")

        # 直接 LLM 调用
        start_time = time.time()
        try:
            system_prompt = self._build_system_prompt(task_type)
            messages = [Message(role=MessageRole.USER, content=request.query)]
            resp = provider.chat(messages, system_prompt=system_prompt)
            elapsed_ms = (time.time() - start_time) * 1000
            self._record_success(model_id, elapsed_ms)
            return self._build_response(resp, model_id, task_type, request.query, elapsed_ms)
        except Exception as e:
            elapsed_ms = (time.time() - start_time) * 1000
            self._record_failure(model_id, elapsed_ms)
            logger.error(f"模型 {model_id} 调用失败: {e}")
            return self._try_fallback(request, task_type, model_id, elapsed_ms)

    def route_stream(
        self,
        request: QueryRequest,
        module_name: str = "general_chat",
    ) -> Iterator[str]:
        """流式路由 - 逐token返回; 异常时自动降级"""
        task_type = request.task_type or self._classify_task(request.query)
        model_id = request.model_preference or self.get_module_default_model(module_name)
        if model_id not in MODEL_CONFIGS:
            model_id = "deepseek"

        config = MODEL_CONFIGS[model_id]
        provider = get_cached_provider(model_id, config)
        if not provider:
            yield self._fallback_response(request.query, task_type, model_id).answer
            return

        system_prompt = self._build_system_prompt(task_type)
        messages = [Message(role=MessageRole.USER, content=request.query)]
        try:
            for token in provider.chat_stream(messages, system_prompt=system_prompt):
                yield token
            self._record_success(model_id, 0)
        except Exception as e:
            self._record_failure(model_id, 0)
            logger.error(f"流式调用失败: {e}")
            yield f"\n[流式异常，已降级为阻塞模式]\n"
            resp = self.route(request, module_name, use_agent=False)
            yield resp.answer

    async def async_route_stream(
        self,
        request: QueryRequest,
        module_name: str = "general_chat",
    ) -> AsyncIterator[str]:
        """异步流式路由"""
        task_type = request.task_type or self._classify_task(request.query)
        model_id = request.model_preference or self.get_module_default_model(module_name)
        if model_id not in MODEL_CONFIGS:
            model_id = "deepseek"

        config = MODEL_CONFIGS[model_id]
        provider = get_cached_provider(model_id, config)
        if not provider:
            yield self._fallback_response(request.query, task_type, model_id).answer
            return

        system_prompt = self._build_system_prompt(task_type)
        messages = [Message(role=MessageRole.USER, content=request.query)]
        try:
            async for token in provider.async_chat_stream(messages, system_prompt=system_prompt):
                yield token
        except Exception as e:
            logger.error(f"异步流式失败: {e}")
            resp = provider.chat(messages, system_prompt=system_prompt)
            yield resp.content

    def route_with_tools(
        self,
        messages: list[Message],
        tools: list[dict],
        model_id: str = "deepseek",
        system_prompt: str = "",
    ) -> LLMResponse:
        """带工具调用的路由 - 用于 Agent 执行"""
        if model_id not in MODEL_CONFIGS:
            model_id = "deepseek"
        config = MODEL_CONFIGS[model_id]
        provider = get_cached_provider(model_id, config)
        if not provider:
            return LLMResponse(content="模型不可用")
        try:
            return provider.chat(messages, tools=tools, system_prompt=system_prompt)
        except Exception as e:
            logger.error(f"工具调用失败: {e}")
            return LLMResponse(content=f"调用失败: {e}")

    def _run_agent(self, graph, request: QueryRequest, module_name: str, model_id: str) -> AnswerResponse:
        """通过 LangGraph Agent 执行"""
        from core.agent_graph import AgentState
        import concurrent.futures

        initial_state: AgentState = {
            "messages": [{"role": "user", "content": request.query}],
            "module": module_name,
            "model_id": model_id,
            "tool_calls": [],
            "pending_tools": [],
            "session_id": request.session_id or f"session_{int(time.time())}",
            "iteration_count": 0,
        }
        config_agent = {"configurable": {"thread_id": initial_state["session_id"]}}

        start_time = time.time()
        try:
            # 用线程+超时包装 Agent 调用，防止 LangGraph 无限阻塞
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(graph.invoke, initial_state, config_agent)
                result = future.result(timeout=120)  # 2分钟超时
        except concurrent.futures.TimeoutError:
            logger.error("Agent 执行超时(120s), 降级为直接调用")
            raise Exception("Agent execution timed out")
        except Exception as e:
            raise e

        elapsed_ms = (time.time() - start_time) * 1000
        final_messages = result.get("messages", [])
        answer = ""
        for m in reversed(final_messages):
            if isinstance(m, dict) and m.get("role") == "assistant":
                answer = m.get("content", "")
                break
        return AnswerResponse(
            answer=answer or "Agent执行完成",
            model_used=f"{model_id}(agent)",
            task_type=TaskType.GENERAL_CHAT,
            sources=[],
            confidence=0.9,
            response_time_ms=elapsed_ms,
        )

    def _try_fallback(
        self, request: QueryRequest, task_type, failed_model: str, elapsed_ms: float
    ) -> AnswerResponse:
        """故障转移: 按优先级尝试其他模型"""
        fallback_order = ["deepseek", "qwen", "doubao", "kimi"]
        for fb_id in fallback_order:
            if fb_id == failed_model:
                continue
            if fb_id not in MODEL_CONFIGS:
                continue
            config = MODEL_CONFIGS[fb_id]
            provider = get_cached_provider(fb_id, config)
            if not provider:
                continue
            try:
                system_prompt = self._build_system_prompt(task_type)
                messages = [Message(role=MessageRole.USER, content=request.query)]
                resp = provider.chat(messages, system_prompt=system_prompt)
                logger.info(f"故障转移: {failed_model} → {fb_id}")
                return self._build_response(
                    resp, f"{fb_id}(fallback)", task_type, request.query, elapsed_ms, confidence=0.7
                )
            except Exception:
                continue

        return AnswerResponse(
            answer=f"抱歉，所有AI服务暂时不可用。请检查API密钥配置后重试。",
            model_used=failed_model,
            task_type=task_type if isinstance(task_type, TaskType) else TaskType.GENERAL_CHAT,
            sources=[],
            confidence=0.0,
            response_time_ms=elapsed_ms,
            suggestions=["请检查API密钥配置", "在设置页面选择可用模型"],
        )

    def _classify_task(self, query: str) -> TaskType:
        from models.schemas import TaskType
        q = query.lower()
        if any(kw in q for kw in ["简历", "优化", "修改", "润色", "cv", "resume"]):
            return TaskType.RESUME_OPTIMIZE
        if any(kw in q for kw in ["面试", "面试题", "面试官", "群面", "模拟面试"]):
            return TaskType.INTERVIEW_QUESTION
        if any(kw in q for kw in ["行业", "趋势", "报告", "分析", "市场", "前景"]):
            return TaskType.INDUSTRY_ANALYSIS
        if any(kw in q for kw in ["职业规划", "发展路径", "转行", "晋升", "未来"]):
            return TaskType.CAREER_PLAN
        if any(kw in q for kw in ["薪资", "工资", "待遇", "年薪", "月薪"]):
            return TaskType.SALARY_QUERY
        if any(kw in q for kw in ["岗位", "招聘", "求职", "找工作", "匹配"]):
            return TaskType.JOB_MATCH
        return TaskType.GENERAL_CHAT

    def _build_system_prompt(self, task_type) -> str:
        from core.prompt_engine import get_system_prompt
        if task_type:
            tt = task_type.value if hasattr(task_type, 'value') else str(task_type)
        else:
            tt = "general_chat"
        return get_system_prompt(tt)

    def _build_response(
        self,
        resp: LLMResponse,
        model_id: str,
        task_type,
        query: str,
        elapsed_ms: float,
        confidence: float = 0.9,
    ) -> AnswerResponse:
        return AnswerResponse(
            answer=resp.content,
            model_used=model_id,
            task_type=task_type if isinstance(task_type, TaskType) else TaskType.GENERAL_CHAT,
            sources=[],
            confidence=confidence,
            response_time_ms=elapsed_ms,
            suggestions=self._generate_suggestions(query, task_type),
        )

    def _fallback_response(self, query: str, task_type, model_id: str) -> AnswerResponse:
        return AnswerResponse(
            answer=f"模型 '{model_id}' 的API密钥未配置。请在设置页面配置密钥或切换到已配置的模型。",
            model_used=model_id,
            task_type=task_type if isinstance(task_type, TaskType) else TaskType.GENERAL_CHAT,
            sources=[],
            confidence=0.0,
            response_time_ms=0.0,
            suggestions=["请配置API密钥", "在设置页面选择可用模型"],
        )

    def _generate_suggestions(self, query: str, task_type) -> list:
        suggestions = {
            TaskType.RESUME_OPTIMIZE: [
                "能帮我看看简历中的项目经历怎么写更好吗？",
                "应届生简历应该重点突出哪些内容？",
            ],
            TaskType.INTERVIEW_QUESTION: [
                "能模拟一次完整的面试流程吗？",
                "如何回答'你最大的缺点是什么'？",
            ],
            TaskType.CAREER_PLAN: [
                "这个专业的毕业生一般都去了哪些公司？",
                "考研和就业该如何选择？",
            ],
            TaskType.GENERAL_CHAT: [
                "当前就业形势怎么样？",
                "应届生如何提高竞争力？",
            ],
        }
        return suggestions.get(task_type, suggestions[TaskType.GENERAL_CHAT])

    def _get_api_key(self, config: dict) -> Optional[str]:
        import os
        return os.getenv(config.get("api_key_env", ""), "")

    def _record_success(self, model_id: str, elapsed_ms: float):
        with self._lock:
            s = self.model_stats[model_id]
            s["total_calls"] += 1
            s["success_count"] += 1
            s["total_time_ms"] += elapsed_ms

    def _record_failure(self, model_id: str, elapsed_ms: float):
        with self._lock:
            s = self.model_stats[model_id]
            s["total_calls"] += 1
            s["fail_count"] += 1
            s["total_time_ms"] += elapsed_ms


model_router = ModelRouter()
