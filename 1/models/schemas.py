"""
Pydantic 数据模型 - 统一的输入输出格式
确保不同大模型的响应格式一致，前端无需适配多模型接口
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class ModelProvider(str, Enum):
    DEEPSEEK = "deepseek"
    QWEN = "qwen"
    DOUBAO = "doubao"
    KIMI = "kimi"


class TaskType(str, Enum):
    RESUME_OPTIMIZE = "resume_optimize"
    INTERVIEW_QUESTION = "interview_question"
    INDUSTRY_ANALYSIS = "industry_analysis"
    CAREER_PLAN = "career_plan"
    JOB_MATCH = "job_match"
    SALARY_QUERY = "salary_query"
    GENERAL_CHAT = "general_chat"


class KnowledgeSource(BaseModel):
    """知识来源标记"""
    source_id: str = Field(description="知识库中的文档ID")
    title: str = Field(description="来源标题")
    url: Optional[str] = Field(default=None, description="原始URL")
    relevance_score: float = Field(description="相关性评分")
    content_snippet: str = Field(description="内容摘要")
    collected_at: Optional[datetime] = Field(default=None, description="采集时间")


class QueryRequest(BaseModel):
    """统一的查询请求"""
    query: str = Field(description="用户问题文本")
    task_type: Optional[TaskType] = Field(default=None, description="任务类型(自动识别)")
    model_preference: Optional[str] = Field(default=None, description="用户偏好的模型(deepseek/qwen/doubao/kimi)")
    use_rag: bool = Field(default=True, description="是否启用RAG检索增强")
    use_search: bool = Field(default=False, description="是否启用联网搜索")
    session_id: Optional[str] = Field(default=None, description="会话ID")
    context: Optional[Dict[str, Any]] = Field(default=None, description="额外上下文信息")


class AnswerResponse(BaseModel):
    """统一的回答响应"""
    answer: str = Field(description="回答内容")
    model_used: str = Field(description="使用的模型标识")
    task_type: TaskType = Field(description="任务类型")
    sources: List[KnowledgeSource] = Field(default_factory=list, description="知识来源列表")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="置信度")
    response_time_ms: float = Field(default=0.0, description="响应时间(毫秒)")
    suggestions: List[str] = Field(default_factory=list, description="追问建议")
    raw_search_results: Optional[List[Dict[str, Any]]] = Field(default=None, description="联网搜索结果(可选)")


class ModelInfo(BaseModel):
    """模型信息"""
    model_id: str
    provider: ModelProvider
    model_name: str
    strengths: List[str]
    is_available: bool
    avg_response_time_ms: float = 0.0
    success_rate: float = 1.0


class ResumeRequest(BaseModel):
    """简历优化请求"""
    original_content: str = Field(description="原始简历内容")
    target_position: str = Field(default="", description="目标岗位")
    target_industry: str = Field(default="", description="目标行业")
    optimization_focus: Optional[List[str]] = Field(default=None, description="优化重点(格式/内容/关键词匹配)")
    model_preference: Optional[str] = Field(default=None)


class InterviewRequest(BaseModel):
    """面试准备请求"""
    position: str = Field(description="面试岗位")
    company: Optional[str] = Field(default="", description="公司名称")
    interview_type: str = Field(default="技术面", description="面试类型(技术面/HR面/群面)")
    difficulty: str = Field(default="中等", description="难度(初级/中等/高级)")
    question_count: int = Field(default=5, ge=1, le=20)
    model_preference: Optional[str] = Field(default=None)


class CareerPlanRequest(BaseModel):
    """职业规划请求"""
    major: str = Field(description="专业")
    grade: str = Field(description="年级(大一~研三)")
    interests: List[str] = Field(default_factory=list, description="兴趣方向")
    skills: List[str] = Field(default_factory=list, description="已有技能")
    target_city: Optional[str] = Field(default="", description="目标城市")
    salary_expectation: Optional[str] = Field(default="", description="期望薪资")
    model_preference: Optional[str] = Field(default=None)


class JobMatchRequest(BaseModel):
    """岗位匹配请求"""
    skills: List[str] = Field(description="技能列表")
    major: str = Field(description="专业")
    expected_city: Optional[str] = Field(default="", description="期望城市")
    expected_salary: Optional[str] = Field(default="", description="期望薪资")
    job_type: Optional[str] = Field(default="全职", description="工作类型(全职/实习)")
    model_preference: Optional[str] = Field(default=None)


class PositionMatchRequest(BaseModel):
    """岗位匹配推荐请求(新)"""
    major: str = Field(description="专业")
    skills: List[str] = Field(default_factory=list, description="技能列表")
    interests: List[str] = Field(default_factory=list, description="兴趣方向")
    expected_city: Optional[str] = Field(default="", description="期望城市")
    expected_salary: Optional[str] = Field(default="", description="期望薪资")
    model_preference: Optional[str] = Field(default=None)


class LearningPathRequest(BaseModel):
    """学习路径请求"""
    position: str = Field(description="目标岗位")
    major: str = Field(default="", description="专业")
    current_skills: List[str] = Field(default_factory=list, description="当前技能")
    model_preference: Optional[str] = Field(default=None)


class LearningResource(BaseModel):
    """学习资源"""
    title: str = Field(description="资源标题")
    url: str = Field(default="", description="资源链接")
    resource_type: str = Field(default="official", description="资源类型(official/project/paper/course)")
    description: str = Field(default="", description="资源描述")
    difficulty: str = Field(default="中级", description="难度级别")


class TechStackItem(BaseModel):
    """技术栈项"""
    category: str = Field(description="技术类别(编程语言/框架/工具/理论基础)")
    name: str = Field(description="技术名称")
    priority: int = Field(default=3, ge=1, le=5, description="学习优先级1-5")
    description: str = Field(default="", description="技术描述")
    learning_resources: List[LearningResource] = Field(default_factory=list, description="相关学习资源")


class PositionMatchResult(BaseModel):
    """岗位匹配结果"""
    position_name: str = Field(description="岗位名称")
    match_score: float = Field(default=0.0, ge=0.0, le=10.0, description="匹配度评分")
    match_reason: str = Field(default="", description="匹配原因")
    responsibilities: str = Field(default="", description="主要职责")
    development_outlook: str = Field(default="", description="发展前景")
    salary_reference: str = Field(default="", description="薪资参考")


class KnowledgeGraphData(BaseModel):
    """知识图谱数据"""
    nodes: List[dict] = Field(default_factory=list, description="图谱节点")
    edges: List[dict] = Field(default_factory=list, description="图谱边")


class SearchRequest(BaseModel):
    """联网搜索请求"""
    keywords: List[str] = Field(description="搜索关键词")
    sources: Optional[List[str]] = Field(default=None, description="指定搜索源")
    max_results: int = Field(default=10, ge=1, le=50)
    auto_store: bool = Field(default=True, description="是否自动存入知识库")


class FeedbackRequest(BaseModel):
    """用户反馈请求(用于模型性能追踪)"""
    session_id: str
    query: str
    model_used: str
    rating: int = Field(ge=1, le=5, description="评分1-5")
    comment: Optional[str] = Field(default="")


# ==================== 语音面试相关模型 ====================

class VoiceSessionInit(BaseModel):
    """语音面试会话初始化"""
    session_id: str = Field(description="会话ID")
    position: str = Field(description="面试岗位")
    interview_type: str = Field(default="技术面", description="面试类型")
    stt_provider: Optional[str] = Field(default="auto", description="STT服务(auto/iflytek/baidu)")
    tts_provider: Optional[str] = Field(default="auto", description="TTS服务(auto/iflytek/baidu)")


class VoiceAudioChunk(BaseModel):
    """语音音频数据"""
    session_id: str
    data: str = Field(description="Base64编码的音频数据")
    format: str = Field(default="pcm", description="音频格式")
    sample_rate: int = Field(default=16000, description="采样率")


class VoiceResponse(BaseModel):
    """语音面试响应"""
    text: str = Field(description="AI面试官文字回复")
    audio: Optional[str] = Field(default=None, description="Base64编码的TTS音频")
    turn: int = Field(default=0, description="对话轮次")


class ResumeGenerationRequest(BaseModel):
    """简历生成请求(SSE)"""
    content: str = Field(description="原始简历内容")
    target_position: str = Field(default="", description="目标岗位")
    target_industry: str = Field(default="", description="目标行业")
    session_id: Optional[str] = Field(default=None)


class ModuleModelConfig(BaseModel):
    """模块模型配置"""
    module: str
    display_name: str
    available_models: list[str]
    current_model: str
