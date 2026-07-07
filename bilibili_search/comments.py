"""Bilibili 评论 API 客户端。

获取视频评论并进行浅层关键词分析和 LLM 语义分析。
"""

from dataclasses import dataclass, field
from .wbi_sign import WbiSigner
from .errors import E401, BilibiliSearchError

REPLY_MAIN_URL = "https://api.bilibili.com/x/v2/reply/main"


@dataclass
class Comment:
    """单条评论。"""
    rpid: int
    content: str
    like_count: int = 0
    reply_count: int = 0
    ctime: int = 0
    member_name: str = ""
    member_level: int = 0


@dataclass
class CommentResult:
    """评论查询结果。"""
    total_count: int = 0
    comments: list[Comment] = field(default_factory=list)
    top_replies: list[Comment] = field(default_factory=list)


@dataclass
class CommentAnalysis:
    """评论分析结果。"""
    positive_ratio: float = 0.0
    mention_keywords: dict[str, int] = field(default_factory=dict)
    representative_comments: list[str] = field(default_factory=list)
    quality_indicators: dict = field(default_factory=dict)
    # LLM 语义分析字段（有 LLM 时填充）
    sentiment_scores: dict[str, str] = field(default_factory=dict)  # rpid -> positive|negative|neutral
    semantic_relevance: float = 0.0  # 评论整体与查询的语义相关度 (0.0-1.0)
    llm_analysis_available: bool = False


class CommentClient:
    """Bilibili 评论客户端。"""

    def __init__(self, signer: WbiSigner | None = None):
        self._signer = signer or WbiSigner()

    def get_comments(
        self,
        oid: int,
        sort: int = 1,     # 0=按时间, 1=按热度
        page: int = 1,
        page_size: int = 20,
    ) -> CommentResult:
        """获取视频评论。

        Args:
            oid: 视频 aid
            sort: 排序方式 (0=时间, 1=热度)
            page: 页码
            page_size: 每页条数 (1-20)

        Returns:
            CommentResult 评论数据
        """
        try:
            data = self._signer.signed_request(REPLY_MAIN_URL, {
                "type": 1,
                "oid": oid,
                "mode": sort,
                "next": page,
                "ps": page_size,
            })
        except BilibiliSearchError as e:
            if "评论" in str(e):
                raise
            # 评论 API 非 WBI 严格接口，降级到无签名请求
            return CommentResult()

        if data.get("code") != 0:
            return CommentResult()

        reply_data = data.get("data", {})
        if not reply_data:
            return CommentResult()

        # 解析评论列表
        comments = []
        for item in (reply_data.get("replies") or []):
            comments.append(Comment(
                rpid=item.get("rpid", 0),
                content=item.get("content", {}).get("message", ""),
                like_count=item.get("like", 0),
                reply_count=item.get("rcount", 0),
                ctime=item.get("ctime", 0),
                member_name=item.get("member", {}).get("uname", ""),
                member_level=item.get("member", {}).get("level_info", {}).get("current_level", 0),
            ))

        # 热门回复（top 评论）
        top_replies = []
        for item in (reply_data.get("top_replies") or []):
            top_replies.append(Comment(
                rpid=item.get("rpid", 0),
                content=item.get("content", {}).get("message", ""),
                like_count=item.get("like", 0),
                reply_count=item.get("rcount", 0),
                ctime=item.get("ctime", 0),
                member_name=item.get("member", {}).get("uname", ""),
            ))

        return CommentResult(
            total_count=reply_data.get("page", {}).get("count", 0),
            comments=comments,
            top_replies=top_replies,
        )

    def analyze(
        self,
        comments: list[Comment],
        keywords: list[str],
    ) -> CommentAnalysis:
        """对评论进行浅层关键词分析。

        深度语义判断由 Claude 完成。

        Args:
            comments: 评论列表
            keywords: 用户意图关键词

        Returns:
            CommentAnalysis 分析结果
        """
        if not comments:
            return CommentAnalysis()

        mention_keywords: dict[str, int] = {}
        positive_count = 0
        total_count = len(comments)
        representative = []

        for comment in comments:
            content_lower = comment.content.lower()
            matched = False

            for kw in keywords:
                if kw.lower() in content_lower:
                    mention_keywords[kw] = mention_keywords.get(kw, 0) + 1
                    matched = True

            # 高赞评论视为正面信号
            if comment.like_count >= 10:
                positive_count += 1
                if matched and len(representative) < 5:
                    representative.append(comment.content)

        # 补充：如果代表性评论不够，取高赞评论
        if len(representative) < 3:
            sorted_comments = sorted(comments, key=lambda c: c.like_count, reverse=True)
            for c in sorted_comments:
                if c.content not in representative and len(representative) < 5:
                    representative.append(c.content)

        return CommentAnalysis(
            positive_ratio=positive_count / total_count if total_count else 0,
            mention_keywords=mention_keywords,
            representative_comments=representative,
            quality_indicators={
                "total_analyzed": total_count,
                "has_timestamp_mentions": any(
                    "分" in c.content and "秒" in c.content
                    for c in comments
                ),
                "high_engagement_ratio": positive_count / total_count if total_count else 0,
            },
        )

    def analyze_semantic(
        self,
        comments: list[Comment],
        query_context: str,
        llm_service=None,
    ) -> CommentAnalysis:
        """使用 LLM 进行评论语义分析，失败时回退到浅层关键词分析。

        Args:
            comments: 评论列表
            query_context: 用户查询上下文
            llm_service: LLMService 实例（可选）

        Returns:
            CommentAnalysis（含语义分析结果或降级结果）
        """
        # 先做浅层分析作为基线
        base = self.analyze(comments, [query_context])

        if llm_service is None or not llm_service.available:
            return base

        # 尝试 LLM 语义分析
        try:
            comment_texts = [c.content for c in comments if c.content]
            if not comment_texts:
                return base

            sentiments = llm_service.analyze_comment_sentiment(
                comment_texts, query_context
            )

            if sentiments:
                sentiment_scores: dict[str, str] = {}
                avg_relevance = 0.0
                for i, s in enumerate(sentiments):
                    if i < len(comments):
                        sentiment_scores[str(comments[i].rpid)] = s.sentiment
                    avg_relevance += s.relevance

                if sentiments:
                    avg_relevance /= len(sentiments)

                base.sentiment_scores = sentiment_scores
                base.semantic_relevance = round(avg_relevance, 2)
                base.llm_analysis_available = True
        except Exception:
            pass  # 降级到浅层分析结果

        return base
