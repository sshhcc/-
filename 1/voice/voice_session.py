"""
语音会话管线
流式处理: Audio In → STT → Agent思考 → TTS → Audio Out
管理单个语音面试会话的全生命周期
"""
import json
import time
from dataclasses import dataclass, field
from typing import Optional, AsyncIterator

from loguru import logger

from voice.stt_service import stt_manager
from voice.tts_service import tts_manager
from services.interview_service import interview_service
from config import VOICE_CONFIG


@dataclass
class VoiceSessionState:
    """语音会话状态"""
    session_id: str
    position: str
    interview_type: str
    conversation_history: list[dict] = field(default_factory=list)
    turn_count: int = 0
    is_active: bool = True
    created_at: float = field(default_factory=time.time)


class VoiceSessionManager:
    """
    语音会话管线管理器
    维护会话状态，编排 STT → Agent → TTS 流程
    """

    def __init__(self):
        self._sessions: dict[str, VoiceSessionState] = {}

    def create_session(self, session_id: str, position: str, interview_type: str = "技术面") -> VoiceSessionState:
        """创建语音面试会话"""
        state = VoiceSessionState(
            session_id=session_id,
            position=position,
            interview_type=interview_type,
        )
        self._sessions[session_id] = state
        logger.info(f"语音会话已创建: {session_id} ({position}/{interview_type})")
        return state

    def get_session(self, session_id: str) -> Optional[VoiceSessionState]:
        return self._sessions.get(session_id)

    def close_session(self, session_id: str):
        state = self._sessions.pop(session_id, None)
        if state:
            state.is_active = False
            logger.info(f"语音会话已关闭: {session_id}")

    async def process_audio_turn(
        self,
        session_id: str,
        audio_bytes: bytes,
    ) -> dict:
        """
        处理一轮语音对话: 音频 → STT → Agent → TTS → 音频
        返回: {text, audio_bytes}
        """
        state = self.get_session(session_id)
        if not state:
            raise ValueError(f"会话不存在: {session_id}")

        # Step 1: STT 语音转文字
        logger.info(f"[{session_id}] STT开始...")
        user_text = await stt_manager.transcribe(audio_bytes)
        logger.info(f"[{session_id}] STT结果: {user_text[:100]}...")

        if not user_text.strip():
            return {"text": "未识别到语音内容，请重新说一遍。", "audio_bytes": None}

        # 记录用户回答
        state.conversation_history.append({
            "role": "candidate",
            "content": user_text,
            "timestamp": time.time(),
        })

        # Step 2: Agent 生成回复
        logger.info(f"[{session_id}] Agent思考中...")
        response = interview_service.voice_interview_turn(
            position=state.position,
            interview_type=state.interview_type,
            user_answer=user_text,
            conversation_history=state.conversation_history,
        )
        agent_text = response.answer
        state.conversation_history.append({
            "role": "interviewer",
            "content": agent_text,
            "timestamp": time.time(),
        })

        state.turn_count += 1

        # Step 3: TTS 合成语音
        logger.info(f"[{session_id}] TTS合成中...")
        try:
            audio_output = await tts_manager.synthesize(
                agent_text,
                voice=VOICE_CONFIG.get("tts_voice", "xiaoyan"),
                speed=VOICE_CONFIG.get("tts_speed", 50),
            )
        except Exception as e:
            logger.error(f"TTS合成失败: {e}")
            audio_output = None

        return {
            "text": agent_text,
            "user_text": user_text,
            "audio_bytes": audio_output,
            "turn": state.turn_count,
            "session_id": session_id,
        }

    async def generate_opening(self, session_id: str) -> dict:
        """生成面试开场白(含语音)"""
        state = self.get_session(session_id)
        if not state:
            raise ValueError(f"会话不存在: {session_id}")

        opening_text = interview_service.generate_voice_opening(state.position, state.interview_type)
        state.conversation_history.append({
            "role": "interviewer",
            "content": opening_text,
            "timestamp": time.time(),
        })

        try:
            audio = await tts_manager.synthesize(opening_text)
        except Exception:
            audio = None

        return {"text": opening_text, "audio_bytes": audio, "turn": 0}

    def get_conversation_summary(self, session_id: str) -> str:
        """获取对话摘要"""
        state = self.get_session(session_id)
        if not state:
            return ""
        lines = []
        for h in state.conversation_history:
            role = "面试官" if h["role"] == "interviewer" else "候选人"
            lines.append(f"{role}: {h['content'][:200]}")
        return "\n\n".join(lines)


voice_session_manager = VoiceSessionManager()
