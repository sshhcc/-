"""
异步工具包装器
使用 asyncio.to_thread 将同步阻塞操作(ChromaDB读写、文档解析、OCR等)
异步解耦，避免阻塞 FastAPI/Streamlit 事件循环
"""
import asyncio
import functools
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar, Callable, Any

from loguru import logger

T = TypeVar("T")

# 全局线程池(限制最大线程数)
_io_executor = ThreadPoolExecutor(max_workers=8, thread_name_prefix="io_worker")
_cpu_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="cpu_worker")


async def run_in_thread(func: Callable[..., T], *args, **kwargs) -> T:
    """在单独线程中执行同步函数(用于I/O密集操作)"""
    return await asyncio.to_thread(func, *args, **kwargs)


async def run_io(func: Callable[..., T], *args, **kwargs) -> T:
    """在IO线程池中执行同步函数"""
    loop = asyncio.get_event_loop()
    partial = functools.partial(func, *args, **kwargs)
    return await loop.run_in_executor(_io_executor, partial)


async def run_cpu(func: Callable[..., T], *args, **kwargs) -> T:
    """在CPU线程池中执行同步函数(用于计算密集操作)"""
    loop = asyncio.get_event_loop()
    partial = functools.partial(func, *args, **kwargs)
    return await loop.run_in_executor(_cpu_executor, partial)


def async_wrap(func: Callable) -> Callable:
    """装饰器: 将同步函数包装为异步(使用 asyncio.to_thread)"""
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        return await asyncio.to_thread(func, *args, **kwargs)
    return wrapper


async def gather_with_concurrency(*coros, limit: int = 5) -> list:
    """带并发限制的 gather"""
    semaphore = asyncio.Semaphore(limit)

    async def limited(coro):
        async with semaphore:
            return await coro

    return await asyncio.gather(*(limited(c) for c in coros))


def shutdown_executors():
    """关闭线程池"""
    _io_executor.shutdown(wait=True)
    _cpu_executor.shutdown(wait=True)
    logger.info("线程池已关闭")
