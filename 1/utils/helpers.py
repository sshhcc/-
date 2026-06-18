"""工具函数"""
import time
import re
from functools import wraps
from typing import List, Dict, Any
from loguru import logger


def log_execution_time(func):
    """记录函数执行时间的装饰器"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        elapsed = (time.time() - start) * 1000
        logger.debug(f"{func.__name__} 执行耗时: {elapsed:.2f}ms")
        return result
    return wrapper


def sanitize_input(text: str, max_length: int = 5000) -> str:
    """清洗用户输入"""
    if not text:
        return ""
    # 去除多余空白
    text = re.sub(r'\s+', ' ', text).strip()
    # 截断过长文本
    if len(text) > max_length:
        text = text[:max_length] + "..."
    return text


def extract_keywords(text: str, top_n: int = 10) -> List[str]:
    """简单关键词提取"""
    stop_words = {"的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都",
                  "一", "一个", "上", "也", "很", "到", "说", "要", "去", "你",
                  "会", "着", "没有", "看", "好", "自己", "这", "他", "她", "它",
                  "们", "那", "什么", "怎么", "如何", "为什么", "可以", "这个"}
    words = re.findall(r'[一-龥a-zA-Z]+', text.lower())
    word_freq = {}
    for w in words:
        if len(w) >= 2 and w not in stop_words:
            word_freq[w] = word_freq.get(w, 0) + 1
    sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)
    return [w for w, _ in sorted_words[:top_n]]


def truncate_text(text: str, max_length: int = 200) -> str:
    """截断文本并添加省略号"""
    if not text:
        return ""
    if len(text) <= max_length:
        return text
    return text[:max_length-3] + "..."


def build_prompt_context(sources: List[Any], query: str) -> str:
    """构建提示上下文"""
    if not sources:
        return query
    parts = ["参考以下资料回答:\n"]
    for i, src in enumerate(sources, 1):
        if hasattr(src, 'content_snippet'):
            parts.append(f"[{i}] {src.content_snippet[:300]}")
        elif isinstance(src, dict):
            parts.append(f"[{i}] {src.get('content', '')[:300]}")
    parts.append(f"\n问题: {query}")
    return "\n".join(parts)


def format_response(text: str, sources: List[Any] = None) -> str:
    """格式化响应文本"""
    result = text.strip()
    if sources:
        result += "\n\n---\n**参考来源:**\n"
        for i, src in enumerate(sources, 1):
            if hasattr(src, 'title'):
                title = src.title
                url = src.url if hasattr(src, 'url') and src.url else ""
                result += f"{i}. {title}"
                if url:
                    result += f" - [查看原文]({url})"
                result += "\n"
    return result
