"""LLM 服务统一接口 — 封装 OpenAI SDK 用于评论语义分析、查询分解等。

所有 LLM 调用都有指数退避重试和优雅降级。
"""

import time
from dataclasses import dataclass, field
from .errors import E104, E105


@dataclass
class CommentSentiment:
    """评论语义情感分析结果。"""
    sentiment: str = "neutral"        # "positive" | "negative" | "neutral" | "mixed"
    relevance: float = 0.0            # 与用户查询的相关度 (0.0-1.0)
    key_points: list[str] = field(default_factory=list)


@dataclass
class QueryDecomposition:
    """查询分解结果 — 将模糊需求拆解为精确子查询。"""
    topics: list[str] = field(default_factory=list)
    keywords_groups: list[list[str]] = field(default_factory=list)
    difficulty: str = ""
    duration_preference: str = ""
    content_type: str = ""


@dataclass
class ContentQualityResult:
    """内容质量评估结果。"""
    score: float = 0.0
    relevance: float = 0.0
    completeness: float = 0.0
    difficulty_match: bool = False


class LLMService:
    """LLM 服务封装，使用 OpenAI SDK。

    兼容任何 OpenAI 格式 API (DashScope / DeepSeek / 本地模型等)。
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str = "gpt-4o-mini",
        max_retries: int = 3,
    ):
        self._model = model
        self._max_retries = max_retries
        self._api_key = api_key
        self._base_url = base_url

        try:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=api_key,
                base_url=base_url,
            )
            self._available = True
        except Exception:
            self._available = False
            self._client = None

    @property
    def available(self) -> bool:
        return self._available

    def _chat(self, system: str, user: str, temperature: float = 0.3) -> str | None:
        """带重试的通用 LLM 调用。"""
        if not self._available or not self._client:
            return None

        for attempt in range(1, self._max_retries + 1):
            try:
                response = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    temperature=temperature,
                    max_tokens=1024,
                )
                content = response.choices[0].message.content
                return content.strip() if content else None
            except Exception:
                if attempt < self._max_retries:
                    time.sleep(2 ** attempt)  # 指数退避: 2, 4, 8 秒
                continue
        return None

    def analyze_comment_sentiment(
        self,
        comments: list[str],
        query_context: str,
    ) -> list[CommentSentiment]:
        """分析多条评论的情感倾向和相关性。

        Args:
            comments: 评论文本列表
            query_context: 用户查询上下文

        Returns:
            CommentSentiment 列表，失败返回空列表
        """
        if not comments:
            return []

        system_prompt = (
            "你是一个评论分析专家。分析每条评论的情感倾向（positive/negative/neutral/mixed）"
            "和与用户查询的相关程度。返回 JSON 数组。"
        )
        user_prompt = f"用户查询: {query_context}\n\n评论列表:\n"
        for i, c in enumerate(comments[:10], 1):  # 最多 10 条
            user_prompt += f"{i}. {c[:200]}\n"
        user_prompt += "\n返回格式: [{\"index\": 1, \"sentiment\": \"positive\", \"relevance\": 0.8, \"key_points\": [\"...\"]}]"

        result = self._chat(system_prompt, user_prompt, temperature=0.3)
        if not result:
            return []

        return self._parse_sentiment_json(result, len(comments))

    def decompose_query(self, query: str) -> QueryDecomposition | None:
        """将模糊的用户查询拆解为精确的子查询和关键词组。"""
        system_prompt = (
            "你是一个搜索策略专家。将用户对B站视频的需求拆解为2-4组搜索关键词。"
            "每组关键词3-4个词，覆盖不同搜索角度。只返回JSON。"
        )
        user_prompt = (
            f"用户需求: {query}\n\n"
            '返回格式: {{"topics": [...], "keywords_groups": [[...], ...], '
            '"difficulty": "入门|进阶|不限", "duration_preference": "短|中|长|不限", '
            '"content_type": "教程|讲解|实操|不限"}}'
        )

        result = self._chat(system_prompt, user_prompt, temperature=0.5)
        if not result:
            return None

        try:
            import json
            data = json.loads(result)
            return QueryDecomposition(
                topics=data.get("topics", []),
                keywords_groups=data.get("keywords_groups", []),
                difficulty=data.get("difficulty", ""),
                duration_preference=data.get("duration_preference", ""),
                content_type=data.get("content_type", ""),
            )
        except (json.JSONDecodeError, TypeError):
            return None

    def evaluate_content_quality(
        self,
        transcript: str,
        query_context: str,
    ) -> ContentQualityResult | None:
        """基于视频字幕评估内容质量和与查询的匹配度。

        Args:
            transcript: 视频字幕文本（截取前 2000 字）
            query_context: 用户查询上下文
        """
        system_prompt = (
            "你是一个内容质量评估专家。基于视频字幕判断内容是否与用户需求匹配。"
            "只返回JSON。"
        )
        user_prompt = (
            f"用户需求: {query_context}\n\n"
            f"视频字幕（前2000字）:\n{transcript[:2000]}\n\n"
            '返回格式: {{"score": 0.85, "relevance": 0.9, '
            '"completeness": 0.8, "difficulty_match": true}}'
        )

        result = self._chat(system_prompt, user_prompt, temperature=0.3)
        if not result:
            return None

        try:
            import json
            data = json.loads(result)
            return ContentQualityResult(
                score=float(data.get("score", 0)),
                relevance=float(data.get("relevance", 0)),
                completeness=float(data.get("completeness", 0)),
                difficulty_match=bool(data.get("difficulty_match", False)),
            )
        except (json.JSONDecodeError, TypeError, ValueError):
            return None

    def generate_recommendation_reason(
        self,
        title: str,
        query: str,
        scores: dict,
    ) -> str | None:
        """为推荐视频生成人类可读的推荐理由。"""
        system_prompt = "你是一个视频推荐助手。基于评分维度生成简洁推荐理由（30字以内）。"
        user_prompt = (
            f"视频: {title}\n用户需求: {query}\n评分: {scores}\n"
            "请生成一条推荐理由。"
        )

        return self._chat(system_prompt, user_prompt, temperature=0.7)

    @staticmethod
    def _parse_sentiment_json(result: str, total: int) -> list[CommentSentiment]:
        """解析情感分析 JSON 结果。"""
        try:
            import json
            items = json.loads(result)
            if not isinstance(items, list):
                return []
            return [
                CommentSentiment(
                    sentiment=item.get("sentiment", "neutral"),
                    relevance=float(item.get("relevance", 0)),
                    key_points=item.get("key_points", []),
                )
                for item in items[:total]
            ]
        except (json.JSONDecodeError, TypeError, ValueError):
            return []
