"""
语音合成服务 (TTS)
双服务: 讯飞语音合成 + 百度语音合成，支持运行时自动降级
"""
import os
import json
import hashlib
import hmac
import base64
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional, AsyncIterator

try:
    import httpx
except ImportError:
    httpx = None

try:
    import websockets
except ImportError:
    websockets = None

from loguru import logger

from config import VOICE_CONFIG


class TTSProvider(ABC):
    """TTS 抽象基类"""

    provider_name: str = "base"

    @abstractmethod
    async def synthesize(self, text: str, voice: str = "xiaoyan", speed: int = 50) -> bytes:
        """将文本合成为 PCM/WAV 音频字节"""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        ...


class IflytekTTS(TTSProvider):
    """讯飞语音合成 TTS"""

    provider_name = "iflytek"

    def __init__(self):
        cfg = VOICE_CONFIG.get("iflytek", {})
        self.app_id = cfg.get("app_id", "")
        self.api_key = cfg.get("api_key", "")
        self.api_secret = cfg.get("api_secret", "")
        self._available = bool(self.app_id and self.api_key and self.api_secret)

    def is_available(self) -> bool:
        return self._available

    def _build_auth_url(self) -> str:
        host = "tts-api.xfyun.cn"
        path = "/v2/tts"
        date = datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S GMT")

        signature_origin = f"host: {host}\ndate: {date}\nGET {path} HTTP/1.1"
        signature = base64.b64encode(
            hmac.new(
                self.api_secret.encode(),
                signature_origin.encode(),
                hashlib.sha256,
            ).digest()
        ).decode()

        authorization_origin = f'api_key="{self.api_key}",algorithm="hmac-sha256",headers="host date request-line",signature="{signature}"'
        authorization = base64.b64encode(authorization_origin.encode()).decode()

        return f"wss://{host}{path}?authorization={authorization}&date={date}&host={host}"

    async def synthesize(self, text: str, voice: str = "xiaoyan", speed: int = 50) -> bytes:
        if not self._available:
            raise RuntimeError("讯飞TTS未配置")

        # 截断过长文本(讯飞单次最多约500字)
        if len(text) > 500:
            text = text[:500]

        if websockets is None:
            logger.warning("websockets未安装，使用REST API降级")
            return await self._rest_synthesize(text, voice, speed)

        try:
            ws_url = self._build_auth_url()
            audio_chunks = []

            async with websockets.connect(ws_url) as ws:
                # 发送合成参数
                params = {
                    "common": {"app_id": self.app_id},
                    "business": {
                        "aue": "raw",
                        "auf": "audio/L16;rate=16000",
                        "vcn": voice,
                        "speed": speed,
                        "tte": "utf8",
                        "volume": 50,
                        "pitch": 50,
                    },
                    "data": {
                        "status": 2,  # 一次性合成
                        "text": base64.b64encode(text.encode()).decode(),
                    },
                }
                await ws.send(json.dumps(params))

                async for msg in ws:
                    resp = json.loads(msg)
                    if resp.get("code") != 0:
                        logger.error(f"讯飞TTS错误: {resp}")
                        break
                    data = resp.get("data", {})
                    if "audio" in data:
                        chunk = base64.b64decode(data["audio"])
                        audio_chunks.append(chunk)
                    if data.get("status") == 2:
                        break

            return b"".join(audio_chunks)

        except Exception as e:
            logger.error(f"讯飞TTS失败: {e}")
            raise

    async def _rest_synthesize(self, text: str, voice: str = "xiaoyan", speed: int = 50) -> bytes:
        """REST API 降级"""
        url = "https://tts-api.xfyun.cn/v2/tts"
        headers = {
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "X-Appid": self.app_id,
            "X-CurTime": str(int(time.time())),
            "X-Param": base64.b64encode(json.dumps({
                "auf": "audio/L16;rate=16000",
                "aue": "raw",
                "voice_name": voice,
                "speed": str(speed),
                "volume": "50",
                "pitch": "50",
                "engine_type": "intp65",
            }).encode()).decode(),
        }
        checksum = hashlib.md5(
            self.api_key.encode() + headers["X-CurTime"].encode() + headers["X-Param"].encode()
        ).hexdigest()
        headers["X-CheckSum"] = checksum

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, content=text.encode(), headers=headers)
            if resp.headers.get("content-type") == "audio/mpeg":
                return resp.content
            data = resp.json() if resp.text else {}
            if data.get("code") == 0:
                return resp.content
            raise RuntimeError(f"讯飞REST TTS错误: {data}")


class BaiduTTS(TTSProvider):
    """百度语音合成 TTS"""

    provider_name = "baidu"

    def __init__(self):
        cfg = VOICE_CONFIG.get("baidu", {})
        self.api_key = cfg.get("api_key", "")
        self.secret_key = cfg.get("secret_key", "")
        self._available = bool(self.api_key and self.secret_key)
        self._access_token: Optional[str] = None
        self._token_expiry: float = 0

    def is_available(self) -> bool:
        return self._available

    async def _get_access_token(self) -> str:
        if self._access_token and time.time() < self._token_expiry:
            return self._access_token
        url = "https://aip.baidubce.com/oauth/2.0/token"
        params = {
            "grant_type": "client_credentials",
            "client_id": self.api_key,
            "client_secret": self.secret_key,
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(url, params=params)
            data = resp.json()
            self._access_token = data.get("access_token", "")
            self._token_expiry = time.time() + data.get("expires_in", 2592000) - 300
            return self._access_token

    async def synthesize(self, text: str, voice: str = "xiaoyan", speed: int = 50) -> bytes:
        if not self._available:
            raise RuntimeError("百度TTS未配置")

        token = await self._get_access_token()
        # 百度TTS: speed 范围 0-15
        spd = max(1, min(15, speed // 7 + 5))
        params = {
            "tex": text,
            "tok": token,
            "cuid": "agent_app",
            "ctp": 1,
            "lan": "zh",
            "spd": spd,
            "pit": 5,
            "vol": 5,
            "per": 0 if voice == "xiaoyan" else 1,  # 0:女声 1:男声
            "aue": 6,  # WAV格式
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post("https://tsn.baidu.com/text2audio", data=params)
            if resp.headers.get("content-type") == "audio/wav":
                return resp.content
            data = resp.json() if resp.text else {}
            logger.error(f"百度TTS错误: {data}")
            raise RuntimeError(f"百度TTS: {data.get('err_msg', 'unknown')}")


class TTSManager:
    """TTS 管理器: 双服务自动降级"""

    def __init__(self):
        primary = VOICE_CONFIG.get("primary_provider", "iflytek")
        self.primary: TTSProvider = IflytekTTS() if primary == "iflytek" else BaiduTTS()
        self.fallback: TTSProvider = BaiduTTS() if primary == "iflytek" else IflytekTTS()

    async def synthesize(self, text: str, voice: str = "xiaoyan", speed: int = 50) -> bytes:
        if self.primary.is_available():
            try:
                return await self.primary.synthesize(text, voice, speed)
            except Exception as e:
                logger.warning(f"主TTS({self.primary.provider_name})失败: {e}，切换到备用")

        if self.fallback.is_available():
            logger.info(f"使用备用TTS: {self.fallback.provider_name}")
            return await self.fallback.synthesize(text, voice, speed)

        raise RuntimeError("所有TTS服务均不可用")


tts_manager = TTSManager()
