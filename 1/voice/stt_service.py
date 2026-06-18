"""
语音识别服务 (STT)
双服务: 讯飞语音听写 + 百度语音识别，支持运行时自动降级
"""
import os
import json
import hashlib
import hmac
import base64
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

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


class STTProvider(ABC):
    """STT 抽象基类"""

    provider_name: str = "base"

    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        """将音频字节流转为文本"""
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """检查服务是否可用"""
        ...


class IflytekSTT(STTProvider):
    """讯飞语音听写 STT"""

    provider_name = "iflytek"

    def __init__(self):
        cfg = VOICE_CONFIG.get("iflytek", {})
        self.app_id = cfg.get("app_id", "")
        self.api_key = cfg.get("api_key", "")
        self.api_secret = cfg.get("api_secret", "")
        self._available = bool(self.app_id and self.api_key and self.api_secret)

    def is_available(self) -> bool:
        return self._available

    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        if not self._available:
            raise RuntimeError("讯飞STT未配置")

        # 构建 WebSocket URL (使用讯飞鉴权)
        ws_url = self._build_auth_url()
        result_text = ""

        if websockets is None:
            logger.warning("websockets未安装，使用REST API降级")
            return await self._rest_transcribe(audio_bytes, sample_rate)

        try:
            async with websockets.connect(ws_url) as ws:
                # 发送开始帧
                start_frame = {
                    "common": {"app_id": self.app_id},
                    "business": {
                        "language": "zh_cn",
                        "domain": "iat",
                        "accent": "mandarin",
                        "vad_eos": 3000,
                    },
                    "data": {
                        "status": 0,
                        "format": "audio/L16;rate=16000",
                        "encoding": "raw",
                        "audio": base64.b64encode(audio_bytes).decode(),
                    },
                }
                await ws.send(json.dumps(start_frame))

                # 发送结束帧
                end_frame = {"data": {"status": 2}}
                await ws.send(json.dumps(end_frame))

                # 接收识别结果
                async for msg in ws:
                    resp = json.loads(msg)
                    if resp.get("code") != 0:
                        logger.error(f"讯飞STT错误: {resp}")
                        break
                    data = resp.get("data", {})
                    if data.get("status") == 2:
                        # 最终结果拼接
                        if "result" in data:
                            ws_data = json.loads(data["result"])
                            texts = [w.get("cw", [{}])[0].get("w", "") for w in ws_data.get("ws", [])]
                            result_text = "".join(texts)
                        break

        except Exception as e:
            logger.error(f"讯飞STT失败: {e}")
            raise

        return result_text

    def _build_auth_url(self) -> str:
        """构建讯飞WebSocket鉴权URL"""
        host = "iat-api.xfyun.cn"
        path = "/v2/iat"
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

    async def _rest_transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        """REST API 降级方案"""
        # 讯飞REST API短语音识别(60秒以内)
        url = "https://iat-api.xfyun.cn/v2/iat"
        headers = {
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "X-Appid": self.app_id,
            "X-CurTime": str(int(time.time())),
            "X-Param": base64.b64encode(json.dumps({
                "engine_type": "sms16k",
                "aue": "raw",
            }).encode()).decode(),
        }
        checksum = hashlib.md5(
            self.api_key.encode() + headers["X-CurTime"].encode() + headers["X-Param"].encode()
        ).hexdigest()
        headers["X-CheckSum"] = checksum

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, content=audio_bytes, headers=headers)
            data = resp.json()
            if data.get("code") == 0:
                return data.get("data", {}).get("result", {}).get("text", "")
            raise RuntimeError(f"讯飞REST STT错误: {data}")


class BaiduSTT(STTProvider):
    """百度语音识别 STT"""

    provider_name = "baidu"

    def __init__(self):
        cfg = VOICE_CONFIG.get("baidu", {})
        self.app_id = cfg.get("app_id", "")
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

    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        if not self._available:
            raise RuntimeError("百度STT未配置")

        token = await self._get_access_token()
        url = "https://vop.baidu.com/server_api"
        payload = {
            "format": "pcm",
            "rate": sample_rate,
            "channel": 1,
            "cuid": self.app_id or "agent_app",
            "token": token,
            "speech": base64.b64encode(audio_bytes).decode(),
            "len": len(audio_bytes),
        }
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload)
            data = resp.json()
            if data.get("err_no") == 0:
                return " ".join(data.get("result", []))
            logger.error(f"百度STT错误: err_no={data.get('err_no')}, msg={data.get('err_msg')}")
            raise RuntimeError(f"百度STT: {data.get('err_msg', 'unknown')}")


class STTManager:
    """STT 管理器: 双服务自动降级"""

    def __init__(self):
        primary = VOICE_CONFIG.get("primary_provider", "iflytek")
        self.primary: STTProvider = IflytekSTT() if primary == "iflytek" else BaiduSTT()
        self.fallback: STTProvider = BaiduSTT() if primary == "iflytek" else IflytekSTT()

    async def transcribe(self, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        """转写，主服务失败时自动降级"""
        if self.primary.is_available():
            try:
                return await self.primary.transcribe(audio_bytes, sample_rate)
            except Exception as e:
                logger.warning(f"主STT({self.primary.provider_name})失败: {e}，切换到备用")

        if self.fallback.is_available():
            logger.info(f"使用备用STT: {self.fallback.provider_name}")
            return await self.fallback.transcribe(audio_bytes, sample_rate)

        raise RuntimeError("所有STT服务均不可用")


stt_manager = STTManager()
