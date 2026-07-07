"""多维度视频评分与排序引擎 v2。

评分维度（均归一化至 0.0-1.0）：
- 内容相关性 (25%)：标题/描述/标签与关键词匹配（含同义词）
- 用户参与度 (15%)：播放/点赞/投币/收藏综合得分（分区自适应）
- 评论质量 (10%)：正面评论比例 + 关键词密度 + LLM语义
- 内容质量 (15%)：字幕摘要分析结果（深度分析时）
- 时效性 (8%)：发布时间衰减函数
- 信号冗余度 (5%)：跨多组关键词命中次数
- 兴趣匹配度 (12%)：基于用户画像的兴趣评分 [v2新增]
- 语义相关性 (10%)：LLM 评论语义分析 [v2新增]
"""

import math
import time
from dataclasses import dataclass, field

from .video_info import VideoDetail
from .comments import CommentAnalysis
from .contract import SubtitleResult
from .synonym_dict import resolve_synonym


@dataclass
class ScoredVideo:
    """评分后的视频候选。"""
    video: VideoDetail
    total_score: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    interest_breakdown: "InterestScore | None" = None  # v2新增


# ─── v2 8维权重 ───

_ENHANCED_WEIGHTS = {
    "relevance": 0.25,
    "popularity": 0.15,
    "comment_quality": 0.10,
    "content_quality": 0.15,
    "freshness": 0.08,
    "signal_redundancy": 0.05,
    "interest_match": 0.12,
    "semantic_relevance": 0.10,
}

# 降级权重（无深度内容分析 + 无 LLM）
_FALLBACK_WEIGHTS = {
    "relevance": 0.30,
    "popularity": 0.20,
    "comment_quality": 0.15,
    "content_quality": 0.00,
    "freshness": 0.12,
    "signal_redundancy": 0.05,
    "interest_match": 0.10,
    "semantic_relevance": 0.08,
}

# ─── 分区自适应流行度权重 ───

CATEGORY_WEIGHTS: dict[str, dict[str, float]] = {
    # 学习/教育类：收藏和投币更有价值
    "education": {"play": 0.8, "like": 2.5, "coin": 4.0, "favorite": 5.0, "comment": 2.0, "share": 2.0},
    # 知识/科技类：投币和分享更重要
    "knowledge": {"play": 1.0, "like": 2.0, "coin": 3.5, "favorite": 4.0, "comment": 2.0, "share": 3.0},
    # 娱乐类：播放和弹幕更重要
    "entertainment": {"play": 1.5, "like": 1.5, "coin": 1.0, "favorite": 2.0, "comment": 3.0, "share": 4.0},
    # 默认（知识区为主的通用权重）
    "default": {"play": 1.0, "like": 2.0, "coin": 3.0, "favorite": 4.0, "comment": 2.0, "share": 3.0},
}


def _get_category(tid: int) -> str:
    """根据 B站分区 ID 推断内容类别。"""
    # tid 映射（简化版，覆盖主要分区）
    if tid in (36, 201, 202, 203, 204, 205, 206, 207):  # 知识/科技
        return "knowledge"
    if tid in (208, 209, 210, 211, 212):  # 校园学习/教育
        return "education"
    if tid in (1, 3, 4, 5, 119, 129, 155, 160, 165):  # 娱乐/生活/游戏
        return "entertainment"
    return "default"


class RelevanceScorer:
    """v2 多维度视频评分器（8维）。"""

    def __init__(self, weights: dict[str, float] | None = None):
        self._weights = weights or _ENHANCED_WEIGHTS.copy()
        self._default_weights = _ENHANCED_WEIGHTS.copy()
        self._profile = None
        self._interest_engine = None

    def set_fallback_mode(self) -> None:
        """切换到降级模式（无深度内容分析时）。"""
        self._weights = _FALLBACK_WEIGHTS.copy()

    def set_profile(self, profile) -> None:
        """注入用户画像，启用兴趣 + 语义增强。"""
        self._profile = profile
        from .interest_engine import InterestEngine
        self._interest_engine = InterestEngine(profile)

    def score(
        self,
        candidates: list[VideoDetail],
        keywords: list[str],
        comment_analyses: dict[str, CommentAnalysis] | None = None,
        subtitle_results: dict[str, SubtitleResult] | None = None,
        cross_hit_counts: dict[str, int] | None = None,
    ) -> list[ScoredVideo]:
        """对候选视频进行评分和排序。

        Args:
            candidates: 候选视频详情列表
            keywords: 用户意图关键词
            comment_analyses: bvid -> CommentAnalysis
            subtitle_results: bvid -> SubtitleResult
            cross_hit_counts: bvid -> 跨多组关键词命中次数

        Returns:
            按 total_score 降序排列的 ScoredVideo 列表
        """
        if comment_analyses is None:
            comment_analyses = {}
        if subtitle_results is None:
            subtitle_results = {}
        if cross_hit_counts is None:
            cross_hit_counts = {}
        has_deep = any(s.content_quality_score is not None for s in subtitle_results.values())
        if not has_deep:
            self.set_fallback_mode()

        scored = []
        for video in candidates:
            ca = comment_analyses.get(video.bvid)
            sr = subtitle_results.get(video.bvid)
            hit_count = cross_hit_counts.get(video.bvid, 1)

            breakdown = {
                "relevance": self._compute_relevance(video, keywords),
                "popularity": self._compute_popularity(video),
                "comment_quality": self._compute_comment_quality(ca),
                "content_quality": self._compute_content_quality(sr),
                "freshness": self._compute_freshness(video),
                "signal_redundancy": self._compute_signal_redundancy(hit_count),
                "interest_match": self._compute_interest_match(video),
                "semantic_relevance": self._compute_semantic_relevance(ca),
            }

            total = sum(
                weight * breakdown[dim]
                for dim, weight in self._weights.items()
            )

            reasons = self._generate_reasons(video, breakdown)

            sv = ScoredVideo(
                video=video,
                total_score=round(total, 4),
                breakdown={k: round(v, 4) for k, v in breakdown.items()},
                reasons=reasons,
            )
            # 附加兴趣评分细分
            if self._interest_engine is not None:
                sv.interest_breakdown = self._interest_engine.score_video(video)
            scored.append(sv)

        # 过滤低分项 (score < 0.15) 并按得分降序排列
        scored = [s for s in scored if s.total_score >= 0.15]
        scored.sort(key=lambda s: s.total_score, reverse=True)
        return scored

    # ─── 各维度计算 ───

    def _compute_relevance(
        self, video: VideoDetail, keywords: list[str]
    ) -> float:
        """标题/描述/标签与关键词的匹配度（含同义词扩展）。"""
        if not keywords:
            return 0.5

        title_lower = video.title.lower()
        desc_lower = video.description.lower()
        tags_lower = " ".join(video.tags).lower()

        score = 0.0
        for kw in keywords:
            kw_lower = kw.lower()
            matched = False

            # 精确匹配
            if kw_lower in title_lower:
                score += 0.6 / len(keywords)
                matched = True
                if title_lower.find(kw_lower) < len(title_lower) * 0.3:
                    score += 0.1 / len(keywords)
            if kw_lower in tags_lower:
                score += 0.25 / len(keywords)
                matched = True
            if kw_lower in desc_lower:
                score += 0.15 / len(keywords)
                matched = True

            # 同义词匹配（精确匹配未命中时尝试）
            if not matched:
                canonical = resolve_synonym(kw_lower)
                if canonical != kw_lower:
                    if canonical in title_lower or canonical in tags_lower:
                        score += 0.35 / len(keywords)  # 同义词得分略低

        return min(score, 1.0)

    def _compute_popularity(self, video: VideoDetail) -> float:
        """对数归一化的用户参与度得分（分区自适应权重）。"""
        cat = _get_category(getattr(video, "tid", 0))
        w = CATEGORY_WEIGHTS.get(cat, CATEGORY_WEIGHTS["default"])

        engagement = (
            video.play_count * w["play"]
            + video.like_count * w["like"]
            + video.coin_count * w["coin"]
            + video.favorite_count * w["favorite"]
            + video.comment_count * w["comment"]
            + video.share_count * w["share"]
        )
        if engagement <= 0:
            return 0.0
        return min(math.log10(engagement) / 8.0, 1.0)

    def _compute_comment_quality(
        self, comment_analysis: CommentAnalysis | None
    ) -> float:
        """评论质量得分（含 LLM 语义增强）。"""
        if comment_analysis is None:
            return 0.0

        positive_score = comment_analysis.positive_ratio
        keyword_score = min(
            sum(comment_analysis.mention_keywords.values()) / 10.0,
            1.0,
        )
        rep_score = min(
            len(comment_analysis.representative_comments) / 5.0,
            1.0,
        )

        base = 0.4 * positive_score + 0.25 * keyword_score + 0.15 * rep_score

        # 有 LLM 语义分析时增强
        if comment_analysis.llm_analysis_available:
            base += 0.2 * comment_analysis.semantic_relevance

        return min(base, 1.0)

    def _compute_content_quality(
        self, subtitle_result: SubtitleResult | None
    ) -> float:
        """基于字幕摘要的内容质量得分。"""
        if subtitle_result is None or not subtitle_result.available:
            return 0.0
        if subtitle_result.content_quality_score is not None:
            return subtitle_result.content_quality_score
        return 0.6 if subtitle_result.summary_data else 0.3

    def _compute_freshness(self, video: VideoDetail) -> float:
        """时效性得分：半年内满分，两年衰减至 0.1。"""
        age_days = (time.time() - video.pubdate) / 86400
        if age_days <= 180:
            return 1.0
        if age_days >= 730:
            return 0.1
        return 1.0 - 0.9 * (age_days - 180) / 550

    def _compute_signal_redundancy(self, hit_count: int) -> float:
        """跨多组关键词命中的冗余信号得分。"""
        if hit_count <= 1:
            return 0.0
        if hit_count >= 5:
            return 1.0
        return (hit_count - 1) / 4.0

    def _compute_interest_match(self, video: VideoDetail) -> float:
        """基于用户画像的兴趣匹配度 [v2新增]。"""
        if self._interest_engine is None:
            return 0.5  # 无画像时中性分
        result = self._interest_engine.score_video(video)
        return result.total

    def _compute_semantic_relevance(
        self, comment_analysis: CommentAnalysis | None
    ) -> float:
        """LLM 评论语义相关度 [v2新增]。"""
        if comment_analysis is None:
            return 0.0
        if comment_analysis.llm_analysis_available:
            return comment_analysis.semantic_relevance
        # 无 LLM 时用浅层关键词密度近似
        if comment_analysis.mention_keywords:
            return min(sum(comment_analysis.mention_keywords.values()) / 10.0, 1.0)
        return 0.3  # 无数据时中性分

    def _generate_reasons(
        self, video: VideoDetail, breakdown: dict[str, float]
    ) -> list[str]:
        """生成人类可读的推荐理由。"""
        reasons = []

        if breakdown.get("relevance", 0) > 0.7:
            reasons.append("标题与需求高度匹配")
        if breakdown.get("popularity", 0) > 0.7:
            reasons.append(f"高热度视频（{video.play_count} 播放）")
        if breakdown.get("comment_quality", 0) > 0.6:
            reasons.append("评论区反馈质量较高")
        if breakdown.get("content_quality", 0) > 0.6:
            reasons.append("字幕内容质量良好")
        if breakdown.get("freshness", 0) > 0.8:
            reasons.append("较新发布的内容")
        elif breakdown.get("freshness", 0) < 0.3:
            reasons.append("发布时间较早但内容经典")
        if breakdown.get("interest_match", 0) > 0.7:
            reasons.append("高度匹配你的兴趣偏好")
        if breakdown.get("semantic_relevance", 0) > 0.6:
            reasons.append("评论区讨论与你的需求相关")

        if video.subtitle.has_subtitle:
            reasons.append("有字幕")
        if video.duration_seconds >= 600:
            reasons.append("内容深度较好（10分钟以上）")

        return reasons
