"""
WebSocket 语音面试处理器
全双工通信: 接收音频帧 → 发送AI语音 + 文本日志
"""
import json
import base64
import asyncio
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from loguru import logger

from voice.voice_session import voice_session_manager
from config import API_CONFIG

router = APIRouter()


@router.websocket("/ws/voice-interview/{session_id}")
async def voice_interview_ws(websocket: WebSocket, session_id: str):
    """语音面试 WebSocket 端点"""
    await websocket.accept()
    logger.info(f"WebSocket连接: {session_id}")

    position = "通用"
    interview_type = "技术面"
    session_created = False
    heartbeat_task = None

    async def heartbeat():
        """心跳发送"""
        while True:
            try:
                await asyncio.sleep(API_CONFIG["ws_heartbeat_interval"])
                await websocket.send_json({"type": "heartbeat", "ts": asyncio.get_event_loop().time()})
            except Exception:
                break

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type", "")

            if msg_type == "init":
                # 初始化语音面试会话
                position = msg.get("position", "通用")
                interview_type = msg.get("interview_type", "技术面")
                state = voice_session_manager.create_session(
                    session_id, position, interview_type
                )
                session_created = True

                # 发送开场白
                opening = await voice_session_manager.generate_opening(session_id)
                await websocket.send_json({
                    "type": "opening",
                    "text": opening["text"],
                    "audio": base64.b64encode(opening["audio_bytes"]).decode() if opening.get("audio_bytes") else None,
                })

                # 启动心跳
                heartbeat_task = asyncio.create_task(heartbeat())

            elif msg_type == "audio":
                # 接收用户语音，处理一轮对话
                if not session_created:
                    await websocket.send_json({"type": "error", "message": "请先发送init初始化会话"})
                    continue

                audio_b64 = msg.get("data", "")
                audio_bytes = base64.b64decode(audio_b64) if audio_b64 else b""

                if not audio_bytes:
                    await websocket.send_json({"type": "error", "message": "音频数据为空"})
                    continue

                result = await voice_session_manager.process_audio_turn(session_id, audio_bytes)

                await websocket.send_json({
                    "type": "response",
                    "text": result["text"],
                    "user_text": result.get("user_text", ""),
                    "audio": base64.b64encode(result["audio_bytes"]).decode() if result.get("audio_bytes") else None,
                    "turn": result.get("turn", 0),
                })

            elif msg_type == "end":
                # 结束面试
                conversation = voice_session_manager.get_conversation_summary(session_id)
                voice_session_manager.close_session(session_id)

                await websocket.send_json({
                    "type": "interview_end",
                    "summary": conversation,
                })

                if heartbeat_task:
                    heartbeat_task.cancel()
                break

            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

            else:
                await websocket.send_json({"type": "error", "message": f"未知消息类型: {msg_type}"})

    except WebSocketDisconnect:
        logger.info(f"WebSocket断开: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket异常: {session_id}: {e}")
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        if heartbeat_task:
            heartbeat_task.cancel()
        if session_created:
            voice_session_manager.close_session(session_id)
