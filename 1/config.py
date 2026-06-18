"""
大学生就业指导 Agent - 全局配置
支持多模型适配(DeepSeek/Qwen/Doubao/Kimi)、全链路RAG、大模型联网搜索
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# 项目路径
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data_storage"
VECTOR_DB_DIR = DATA_DIR / "chromadb"
CACHE_DIR = DATA_DIR / "cache"
LOG_DIR = DATA_DIR / "logs"

for d in [DATA_DIR, VECTOR_DB_DIR, CACHE_DIR, LOG_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# ==================== 多模型配置 ====================
MODEL_CONFIGS = {
    "deepseek": {
        "provider": "deepseek",
        "model_name": "deepseek-V4",
        "display_name": "DeepSeek 深度求索",
        "api_key_env": "DEEPSEEK_API_KEY",
        "base_url": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        "strengths": ["逻辑推理", "代码生成", "长文本分析", "性价比高"],
        "max_tokens": 4096,
        "temperature": 0.7,
    },
    "qwen": {
        "provider": "qwen",
        "model_name": "qwen-plus",
        "display_name": "通义千问 (Qwen)",
        "api_key_env": "QWEN_API_KEY",
        "base_url": os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        "strengths": ["中文理解", "创意写作", "多轮对话", "知识问答"],
        "max_tokens": 4096,
        "temperature": 0.7,
    },
    "doubao": {
        "provider": "doubao",
        "model_name": "doubao-pro-32k",
        "display_name": "豆包 (Doubao)",
        "api_key_env": "DOUBAO_API_KEY",
        "base_url": os.getenv("DOUBAO_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3"),
        "strengths": ["中文对话", "内容生成", "文本润色", "性价比高"],
        "max_tokens": 4096,
        "temperature": 0.7,
    },
    "kimi": {
        "provider": "kimi",
        "model_name": "moonshot-v1-32k",
        "display_name": "Kimi 月之暗面",
        "api_key_env": "KIMI_API_KEY",
        "base_url": os.getenv("KIMI_BASE_URL", "https://api.moonshot.cn/v1"),
        "strengths": ["长文本处理", "中文理解", "多轮对话", "面试题生成"],
        "max_tokens": 4096,
        "temperature": 0.7,
    },
}

# ==================== 每模块独立模型配置 ====================
# 每个功能模块均可从4个模型中随意切换，前端单独配置
MODULE_MODEL_CONFIG = {
    "resume": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "doubao",
        "display_name": "简历优化",
    },
    "interview": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "kimi",
        "display_name": "模拟面试",
    },
    "career": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "qwen",
        "display_name": "职业规划",
    },
    "job_match": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "doubao",
        "display_name": "求职匹配与学习资源",
    },
    "learning_resource": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "deepseek",
        "display_name": "学习资源搜索",
    },
    "general_chat": {
        "available": ["deepseek", "qwen", "doubao", "kimi"],
        "default": "deepseek",
        "display_name": "通用问答",
    },
}

# 任务到模块的映射(兼容旧 TASK_MODEL_MAPPING)
TASK_MODULE_MAP = {
    "resume_optimize": "resume",
    "interview_question": "interview",
    "industry_analysis": "career",
    "career_plan": "career",
    "job_match": "job_match",
    "salary_query": "job_match",
    "general_chat": "general_chat",
}

# 兼容旧代码的任务模型映射
TASK_MODEL_MAPPING = {
    task: MODULE_MODEL_CONFIG[module]["default"]
    for task, module in TASK_MODULE_MAP.items()
}

# ==================== RAG 配置 ====================
RAG_CONFIG = {
    "embedding_model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "chunk_size": 1000,
    "chunk_overlap": 200,
    "retrieval_top_k": 5,
    "similarity_threshold": 0.7,
    "collection_name": "career_guidance",
    "cache_ttl_short": 3600,       # 1小时 (高频数据)
    "cache_ttl_long": 86400,       # 24小时 (低频数据)
}

# ==================== 联网搜索配置 ====================
SEARCH_CONFIG = {
    # 搜索引擎: tavily (AI优化, 免费1000次/月), duckduckgo (免费, 无需API Key)
    "search_engine": os.getenv("SEARCH_ENGINE", "tavily"),

    # Tavily API 配置
    "tavily_api_key": os.getenv("TAVILY_API_KEY", ""),
    "tavily_search_depth": "advanced",  # basic (快速) / advanced (深入, 消耗更多额度)
    "tavily_include_answer": True,       # 是否包含AI生成的答案摘要
    "tavily_max_results": 10,

    # DuckDuckGo 搜索区域 (search_engine=duckduckgo 时生效)
    "region": "cn-zh",

    # 内容提取: jina (在线AI, 免费), trafilatura (本地), auto (自动选择)
    "extract_mode": "auto",
    "extract_max_length": 5000,  # 正文最大长度

    # RAG 缓存
    "rag_cache_threshold": 0.85,  # 相似度阈值, 高于此值视为缓存命中
    "search_cache_ttl": 3600,      # 搜索结果缓存1小时

    # 搜索策略
    "max_parallel_queries": 3,     # 并行搜索查询数上限
    "extract_top_n": 5,            # 提取前N个URL的正文
    "max_retries": 2,              # 搜索失败重试次数
    "search_timeout": 30,

    # 定时搜索
    "daily_search_time": "09:00",
    "search_keywords": [
        "2025届校招岗位",
        "互联网行业应届生薪资",
        "产品经理求职要求",
        "软件工程师面试题",
        "金融行业校招",
        "人工智能岗位要求",
    ],
}

# ==================== Agent 配置 ====================
AGENT_CONFIG = {
    "app_name": "大学生就业指导智能助手",
    "app_version": "3.0.0",
    "max_history_length": 20,
    "session_timeout": 3600,
    "max_agent_iterations": 10,
    "enable_tool_parallel": True,
    "checkpointer_db_path": str(DATA_DIR / "agent_checkpoints.sqlite"),
}

# ==================== 语音服务配置 ====================
VOICE_CONFIG = {
    # 讯飞语音服务
    "iflytek": {
        "app_id": os.getenv("IFLYTEK_APP_ID", ""),
        "api_key": os.getenv("IFLYTEK_API_KEY", ""),
        "api_secret": os.getenv("IFLYTEK_API_SECRET", ""),
        "stt_url": "wss://iat-api.xfyun.cn/v2/iat",
        "tts_url": "wss://tts-api.xfyun.cn/v2/tts",
    },
    # 百度语音服务
    "baidu": {
        "app_id": os.getenv("BAIDU_SPEECH_APP_ID", ""),
        "api_key": os.getenv("BAIDU_SPEECH_API_KEY", ""),
        "secret_key": os.getenv("BAIDU_SPEECH_SECRET_KEY", ""),
        "stt_url": "https://vop.baidu.com/server_api",
        "tts_url": "https://tsn.baidu.com/text2audio",
    },
    # 降级策略: iflytek 为主, baidu 为备
    "primary_provider": "iflytek",
    "fallback_provider": "baidu",
    "stt_sample_rate": 16000,
    "stt_language": "zh_cn",
    "tts_voice": "xiaoyan",
    "tts_speed": 50,
}

# ==================== WebSocket / SSE 服务配置 ====================
API_CONFIG = {
    "fastapi_host": "0.0.0.0",
    "fastapi_port": 8502,
    "streamlit_host": "0.0.0.0",
    "streamlit_port": 8501,
    "ws_heartbeat_interval": 30,
    "sse_retry_timeout": 3000,
}

# ==================== 模型选择 Prompt 模板 ====================
MODEL_SELECTOR_PROMPT = """你是一个模型路由专家。根据用户的问题类型，选择最合适的大模型。

任务类型分类:
- resume_optimize: 简历优化、文字润色 → doubao
- interview_question: 面试题生成、模拟面试 → kimi
- industry_analysis: 行业分析、数据报告 → deepseek
- career_plan: 职业规划、长期发展 → qwen
- job_match: 岗位匹配、求职建议 → doubao
- salary_query: 薪资查询、待遇分析 → deepseek
- general_chat: 通用对话 → deepseek

用户问题: {user_query}

请只返回任务类型标签（如 resume_optimize），不要返回其他内容。"""
