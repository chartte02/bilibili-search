"""统一错误分类系统。"""

from enum import Enum
from dataclasses import dataclass, field


class ErrorLevel(Enum):
    FATAL = "fatal"          # 无法继续，需用户干预
    RECOVERABLE = "recoverable"  # 可自动重试或降级
    WARNING = "warning"      # 不影响主流程


@dataclass
class ErrorInfo:
    code: str
    level: ErrorLevel
    message: str
    hint: str = ""
    doc_url: str = ""


# ─── WBI 签名错误 ───

E101 = ErrorInfo(
    code="E101",
    level=ErrorLevel.FATAL,
    message="无法连接至 Bilibili API 获取 WBI 密钥",
    hint="检查网络连接，确认 api.bilibili.com 可访问",
)

E102 = ErrorInfo(
    code="E102",
    level=ErrorLevel.RECOVERABLE,
    message="WBI 密钥接口被限流",
    hint="等待后自动重试，建议等待 60 秒",
)

E103 = ErrorInfo(
    code="E103",
    level=ErrorLevel.FATAL,
    message="API 响应中缺少 wbi_img 字段，可能 B 站已变更接口",
    hint="请检查 bilibili-API-collect 以获取最新接口文档",
)

# ─── 搜索错误 ───

E201 = ErrorInfo(
    code="E201",
    level=ErrorLevel.RECOVERABLE,
    message="搜索无结果",
    hint="尝试使用不同的关键词重新搜索",
)

E202 = ErrorInfo(
    code="E202",
    level=ErrorLevel.RECOVERABLE,
    message="搜索 API 被限流",
    hint="等待后自动重试",
)

# ─── 视频信息错误 ───

E301 = ErrorInfo(
    code="E301",
    level=ErrorLevel.WARNING,
    message="视频不可用（已删除或设为私有）",
    hint="跳过此视频继续处理",
)

# ─── 评论错误 ───

E401 = ErrorInfo(
    code="E401",
    level=ErrorLevel.WARNING,
    message="评论不可用（可能已关闭）",
    hint="跳过评论分析，使用其他维度评分",
)

# ─── 子技能集成错误 ───

E501 = ErrorInfo(
    code="E501",
    level=ErrorLevel.WARNING,
    message="bilibili-subtitle 技能不可用",
    hint="将跳过深度内容分析，使用元数据维度评分。安装方法见 https://github.com/HamsteRider-m/bilibili-subtitle",
)

# ─── LLM 相关 ───

E104 = ErrorInfo(
    code="E104",
    level=ErrorLevel.RECOVERABLE,
    message="LLM 服务不可用",
    hint="检查 OPENAI_API_KEY 环境变量或 --api-key 参数，无 LLM 时将使用常规评分",
)

E105 = ErrorInfo(
    code="E105",
    level=ErrorLevel.RECOVERABLE,
    message="LLM API 调用失败",
    hint="将自动重试（最多 3 次），失败后降级到浅层分析",
)

# ─── 同义词相关 ───

E106 = ErrorInfo(
    code="E106",
    level=ErrorLevel.WARNING,
    message="同义词扩展失败",
    hint="将使用原始关键词继续搜索",
)

# ─── Agent 相关 ───

E601 = ErrorInfo(
    code="E601",
    level=ErrorLevel.RECOVERABLE,
    message="Agent 搜索循环中断",
    hint="将返回已完成的搜索轮次结果",
)

# ─── 通用错误 ───

E901 = ErrorInfo(
    code="E901",
    level=ErrorLevel.FATAL,
    message="网络请求超时",
    hint="检查网络连接后重试",
)

E902 = ErrorInfo(
    code="E902",
    level=ErrorLevel.FATAL,
    message="环境不满足要求",
    hint="请确保 Python >= 3.11 且网络可用",
)


class BilibiliSearchError(Exception):
    """基础异常类。"""
    def __init__(self, error_info: ErrorInfo, detail: str = ""):
        self.error_info = error_info
        self.detail = detail
        msg = f"[{error_info.code}] {error_info.message}"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)
