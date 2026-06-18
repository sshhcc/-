"""
LLMProvider 统一抽象层
封装 DeepSeek / Qwen / Doubao / Kimi 的消息格式、工具调用字段适配
支持流式调用 → 阻塞模式自动降级
"""
import os
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, AsyncIterator, Iterator, Any, Callable
from enum import Enum

import openai
from loguru import logger


# ==================== 统一数据结构 ====================

class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass
class ToolCall:
    """统一的工具调用结构"""
    id: str
    name: str
    arguments: dict

    @classmethod
    def from_openai(cls, tc: Any) -> "ToolCall":
        if isinstance(tc, dict):
            return cls(
                id=tc.get("id", ""),
                name=tc.get("function", {}).get("name", ""),
                arguments=json.loads(tc.get("function", {}).get("arguments", "{}")),
            )
        return cls(
            id=getattr(tc, "id", ""),
            name=getattr(tc.function, "name", "") if hasattr(tc, "function") else "",
            arguments=json.loads(getattr(tc.function, "arguments", "{}")) if hasattr(tc, "function") else {},
        )


@dataclass
class Message:
    """统一的消息结构"""
    role: MessageRole
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str = ""
    name: str = ""

    def to_openai_format(self) -> dict:
        msg: dict = {"role": self.role.value, "content": self.content}
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": json.dumps(tc.arguments, ensure_ascii=False)},
                }
                for tc in self.tool_calls
            ]
        if self.tool_call_id:
            msg["tool_call_id"] = self.tool_call_id
        if self.name:
            msg["name"] = self.name
        return msg


@dataclass
class LLMResponse:
    """统一的 LLM 响应"""
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict = field(default_factory=dict)
    model: str = ""


# ==================== Provider 抽象基类 ====================

class LLMProvider(ABC):
    """LLM Provider 抽象基类"""

    provider_name: str = "base"

    # 全局请求超时（秒），防止 API 调用无限阻塞
    CHAT_TIMEOUT = 60.0
    STREAM_TIMEOUT = 120.0

    def __init__(self, api_key: str, base_url: str, model_name: str, **kwargs):
        self.api_key = api_key
        self.base_url = base_url
        self.model_name = model_name
        self.max_tokens = kwargs.get("max_tokens", 4096)
        self.temperature = kwargs.get("temperature", 0.7)
        self.extra_config = kwargs
        self._client: Optional[openai.OpenAI] = None
        self._async_client: Optional[openai.AsyncOpenAI] = None

    def _get_client(self) -> openai.OpenAI:
        if self._client is None:
            self._client = openai.OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.CHAT_TIMEOUT,
                max_retries=1,
            )
        return self._client

    def _get_async_client(self) -> openai.AsyncOpenAI:
        if self._async_client is None:
            self._async_client = openai.AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.CHAT_TIMEOUT,
                max_retries=1,
            )
        return self._async_client

    def chat(
        self,
        messages: list[Message],
        tools: Optional[list[dict]] = None,
        system_prompt: str = "",
    ) -> LLMResponse:
        """同步聊天(阻塞模式)"""
        openai_messages = self._build_messages(messages, system_prompt)
        kwargs = {
            "model": self.model_name,
            "messages": openai_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if tools:
            kwargs["tools"] = self._adapt_tools(tools)

        client = self._get_client()
        start = time.time()
        response = client.chat.completions.create(**kwargs)
        elapsed = (time.time() - start) * 1000
        logger.debug(f"[{self.provider_name}] sync chat: {elapsed:.0f}ms")
        return self._parse_response(response)

    async def async_chat(
        self,
        messages: list[Message],
        tools: Optional[list[dict]] = None,
        system_prompt: str = "",
    ) -> LLMResponse:
        """异步聊天"""
        openai_messages = self._build_messages(messages, system_prompt)
        kwargs = {
            "model": self.model_name,
            "messages": openai_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        if tools:
            kwargs["tools"] = self._adapt_tools(tools)

        client = self._get_async_client()
        response = await client.chat.completions.create(**kwargs)
        return self._parse_response(response)

    def chat_stream(
        self,
        messages: list[Message],
        tools: Optional[list[dict]] = None,
        system_prompt: str = "",
    ) -> Iterator[str]:
        """同步流式聊天; 异常时自动降级为阻塞模式"""
        try:
            yield from self._stream_impl(messages, tools, system_prompt)
        except Exception as e:
            logger.warning(f"[{self.provider_name}] stream failed ({e}), falling back to blocking")
            resp = self.chat(messages, tools, system_prompt)
            yield resp.content

    async def async_chat_stream(
        self,
        messages: list[Message],
        tools: Optional[list[dict]] = None,
        system_prompt: str = "",
    ) -> AsyncIterator[str]:
        """异步流式聊天; 异常时自动降级"""
        try:
            async for chunk in self._async_stream_impl(messages, tools, system_prompt):
                yield chunk
        except Exception as e:
            logger.warning(f"[{self.provider_name}] async stream failed ({e}), falling back to blocking")
            resp = await self.async_chat(messages, tools, system_prompt)
            yield resp.content

    def _stream_impl(
        self, messages: list[Message], tools: Optional[list[dict]], system_prompt: str
    ) -> Iterator[str]:
        openai_messages = self._build_messages(messages, system_prompt)
        kwargs = {
            "model": self.model_name,
            "messages": openai_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": True,
            "timeout": self.STREAM_TIMEOUT,
        }
        if tools:
            kwargs["tools"] = self._adapt_tools(tools)
        client = self._get_client()
        for chunk in client.chat.completions.create(**kwargs):
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    async def _async_stream_impl(
        self, messages: list[Message], tools: Optional[list[dict]], system_prompt: str
    ) -> AsyncIterator[str]:
        openai_messages = self._build_messages(messages, system_prompt)
        kwargs = {
            "model": self.model_name,
            "messages": openai_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": True,
            "timeout": self.STREAM_TIMEOUT,
        }
        if tools:
            kwargs["tools"] = self._adapt_tools(tools)
        client = self._get_async_client()
        async for chunk in await client.chat.completions.create(**kwargs):
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    def _build_messages(self, messages: list[Message], system_prompt: str = "") -> list[dict]:
        """构建 OpenAI 格式消息列表; 子类可重写以适配厂商差异"""
        result = []
        if system_prompt:
            result.append({"role": "system", "content": system_prompt})
        for m in messages:
            result.append(m.to_openai_format())
        return result

    def _adapt_tools(self, tools: list[dict]) -> list[dict]:
        """适配工具定义; 子类可重写以处理厂商差异"""
        return tools

    def _parse_response(self, response: Any) -> LLMResponse:
        choice = response.choices[0]
        msg = choice.message
        tool_calls = []
        if msg.tool_calls:
            tool_calls = [ToolCall.from_openai(tc) for tc in msg.tool_calls]
        usage = {}
        if hasattr(response, "usage") and response.usage:
            usage = {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            }
        return LLMResponse(
            content=msg.content or "",
            tool_calls=tool_calls,
            finish_reason=choice.finish_reason or "stop",
            usage=usage,
            model=response.model,
        )

    @abstractmethod
    def get_tool_schema(self) -> dict:
        """返回此 provider 的工具调用 schema 规范"""
        ...


# ==================== 具体 Provider 实现 ====================

class DeepSeekProvider(LLMProvider):
    provider_name = "deepseek"

    def get_tool_schema(self) -> dict:
        return {"type": "function", "function": {"name": "", "parameters": {}}}

    def _adapt_tools(self, tools: list[dict]) -> list[dict]:
        # DeepSeek 完全兼容 OpenAI function calling
        return tools


class QwenProvider(LLMProvider):
    provider_name = "qwen"

    def get_tool_schema(self) -> dict:
        return {"type": "function", "function": {"name": "", "parameters": {}}}

    def _adapt_tools(self, tools: list[dict]) -> list[dict]:
        # Qwen DashScope 兼容 OpenAI 格式
        return tools

    def _build_messages(self, messages: list[Message], system_prompt: str = "") -> list[dict]:
        # Qwen 需要将 system prompt 放在第一条 user message 中
        result = []
        if system_prompt:
            result.append({"role": "system", "content": system_prompt})
        for m in messages:
            fmt = m.to_openai_format()
            # Qwen 对 tool 角色的 name 字段有特殊要求
            if fmt["role"] == "tool" and not fmt.get("name"):
                fmt["name"] = m.name or "unknown"
            result.append(fmt)
        return result


class DoubaoProvider(LLMProvider):
    provider_name = "doubao"

    def get_tool_schema(self) -> dict:
        return {"type": "function", "function": {"name": "", "parameters": {}}}

    def _adapt_tools(self, tools: list[dict]) -> list[dict]:
        # 豆包火山引擎兼容 OpenAI 格式
        return tools


class KimiProvider(LLMProvider):
    provider_name = "kimi"

    def get_tool_schema(self) -> dict:
        return {"type": "function", "function": {"name": "", "parameters": {}}}

    def _adapt_tools(self, tools: list[dict]) -> list[dict]:
        # Kimi Moonshot 兼容 OpenAI 格式
        return tools

    def _build_messages(self, messages: list[Message], system_prompt: str = "") -> list[dict]:
        # Kimi 对 system role 的处理
        result = []
        if system_prompt:
            result.append({"role": "system", "content": system_prompt})
        for m in messages:
            result.append(m.to_openai_format())
        return result


# ==================== Provider 工厂 ====================

PROVIDER_CLASSES: dict[str, type[LLMProvider]] = {
    "deepseek": DeepSeekProvider,
    "qwen": QwenProvider,
    "doubao": DoubaoProvider,
    "kimi": KimiProvider,
}


def create_provider(model_id: str, config: dict) -> Optional[LLMProvider]:
    """根据 model_id 和配置创建对应的 Provider 实例"""
    cls = PROVIDER_CLASSES.get(config.get("provider", ""))
    if cls is None:
        logger.error(f"未知的 provider 类型: {config.get('provider')}")
        return None

    api_key = os.getenv(config.get("api_key_env", ""), "")
    if not api_key:
        return None

    return cls(
        api_key=api_key,
        base_url=config["base_url"],
        model_name=config["model_name"],
        max_tokens=config.get("max_tokens", 4096),
        temperature=config.get("temperature", 0.7),
    )


def get_provider_for_module(
    module_name: str,
    model_configs: dict,
    module_model_config: dict,
    model_preference: Optional[str] = None,
) -> tuple[Optional[LLMProvider], str]:
    """
    获取指定模块当前应使用的 Provider
    返回 (provider_instance, model_id)
    """
    module_cfg = module_model_config.get(module_name, {})
    available = module_cfg.get("available", ["deepseek"])
    default = module_cfg.get("default", "deepseek")

    model_id = model_preference if model_preference in available else default
    if model_id not in model_configs:
        model_id = "deepseek"

    config = model_configs.get(model_id, {})
    provider = create_provider(model_id, config)
    return provider, model_id


# ==================== 全局 Provider 缓存 ====================

_provider_cache: dict[str, LLMProvider] = {}


def get_cached_provider(model_id: str, config: dict) -> Optional[LLMProvider]:
    """带缓存的 provider 获取"""
    if model_id not in _provider_cache:
        _provider_cache[model_id] = create_provider(model_id, config)
    return _provider_cache[model_id]


def clear_provider_cache():
    _provider_cache.clear()
