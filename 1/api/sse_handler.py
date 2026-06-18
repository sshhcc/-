"""
SSE 实时日志推送处理器
简历生成过程实时推送: 解析 → RAG检索 → AI优化 → 完成
"""
import json
import asyncio
import uuid
from typing import Optional, AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from loguru import logger

from services.resume_service import resume_service, SSEEvent
from utils.doc_parser import parse_resume_async
from config import API_CONFIG

router = APIRouter()


# 全局进度存储(简化版，生产应使用 Redis)
_sse_progress: dict[str, list[dict]] = {}


async def generate_sse_events(
    file_content: str,
    target_position: str,
    target_industry: str,
    session_id: str,
) -> AsyncIterator[str]:
    """生成SSE事件流"""
    events: list[dict] = []

    def log_event(event: str, data: str, step: str = "", progress: int = 0):
        ev = {
            "event": event,
            "data": data,
            "step": step,
            "progress": progress,
        }
        events.append(ev)
        _sse_progress[session_id] = events

    try:
        log_event("start", "开始简历优化流程", "start", 0)
        yield f"event: start\ndata: {json.dumps({'message': '开始简历优化流程', 'progress': 0}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)

        # Step 1: 文档解析
        log_event("log", f"文档解析完成，共 {len(file_content)} 字符", "parse", 15)
        yield f"event: log\ndata: {json.dumps({'step': 'parse', 'message': f'文档解析完成，共 {len(file_content)} 字符', 'progress': 15}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.1)

        # Step 2: RAG检索
        if target_position:
            log_event("log", f"检索目标岗位「{target_position}」相关要求...", "rag", 25)
            yield f"event: log\ndata: {json.dumps({'step': 'rag', 'message': f'检索目标岗位「{target_position}」相关要求...', 'progress': 25}, ensure_ascii=False)}\n\n"
            await asyncio.sleep(0.1)

            from core.rag_engine import rag_engine
            sources = await rag_engine.retrieve_async(f"{target_position} 岗位要求 招聘 JD", top_k=3)
            if sources:
                log_event("log", f"检索到 {len(sources)} 条相关岗位知识", "rag", 35)
                yield f"event: log\ndata: {json.dumps({'step': 'rag', 'message': f'检索到 {len(sources)} 条相关岗位知识', 'progress': 35}, ensure_ascii=False)}\n\n"
            else:
                log_event("log", "未检索到相关岗位知识，使用通用模板", "rag", 35)
                yield f"event: log\ndata: {json.dumps({'step': 'rag', 'message': '未检索到相关岗位知识，使用通用模板', 'progress': 35}, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.2)

        # Step 3: AI优化(流式)
        log_event("log", "AI正在优化简历内容...", "ai", 40)
        yield f"event: log\ndata: {json.dumps({'step': 'ai', 'message': 'AI正在优化简历内容...', 'progress': 40}, ensure_ascii=False)}\n\n"

        # 使用流式输出
        from models.schemas import QueryRequest, TaskType
        from core.model_router import model_router
        from core.rag_engine import rag_engine

        rag_context = ""
        if target_position:
            sources = rag_engine.retrieve(f"{target_position} 岗位要求 招聘 JD", top_k=3)
            if sources:
                rag_context = rag_engine.build_context_for_llm(f"{target_position} 岗位要求", sources)

        query = f"{rag_context}\n\n请优化以下简历内容，目标岗位: {target_position or '通用'}"
        if target_industry:
            query += f"\n目标行业: {target_industry}"
        query += f"\n\n原始简历:\n{file_content}"
        query += "\n\n请提供优化后的完整简历，并说明主要改进点。"

        qr = QueryRequest(query=query, task_type=TaskType.RESUME_OPTIMIZE, use_rag=True)

        # 逐token流式推送
        full_response = ""
        for token in model_router.route_stream(qr, module_name="resume"):
            full_response += token
            if len(full_response) % 50 == 0:  # 每50字符推送一次进度
                progress = min(40 + int(len(full_response) / max(len(file_content), 1) * 50), 90)
                yield f"event: stream\ndata: {json.dumps({'token': token, 'progress': progress}, ensure_ascii=False)}\n\n"

        log_event("ai", f"AI优化完成", "ai", 85)
        yield f"event: log\ndata: {json.dumps({'step': 'ai', 'message': 'AI优化完成', 'progress': 85}, ensure_ascii=False)}\n\n"

        # Step 4: 完成
        log_event("done", "简历优化完成", "done", 100)
        yield f"event: done\ndata: {json.dumps({'message': '简历优化完成!', 'result': full_response, 'progress': 100}, ensure_ascii=False)}\n\n"

    except Exception as e:
        logger.error(f"SSE异常: {e}")
        yield f"event: error\ndata: {json.dumps({'message': str(e)}, ensure_ascii=False)}\n\n"


@router.post("/sse/resume-generation")
async def start_resume_generation(request: Request):
    """启动简历优化SSE流"""
    body = await request.json()
    file_content = body.get("content", "")
    target_position = body.get("target_position", "")
    target_industry = body.get("target_industry", "")
    session_id = body.get("session_id") or str(uuid.uuid4())

    if not file_content:
        return {"error": "简历内容为空"}

    return StreamingResponse(
        generate_sse_events(file_content, target_position, target_industry, session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sse/resume-progress/{session_id}")
async def get_resume_progress(session_id: str):
    """获取简历优化进度"""
    events = _sse_progress.get(session_id, [])
    if not events:
        return {"progress": 0, "events": []}
    last = events[-1]
    return {"progress": last.get("progress", 0), "events": events[-10:]}  # 最近10个事件
