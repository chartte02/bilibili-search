"""多维度视频评分与排序引擎。

评分维度（均归一化至 0.0-1.0）：
- 内容相关性 (30%)：标题/描述/标签与关键词匹配
- 用户参与度 (20%)：播放/点赞/投币/收藏综合得分
- 评论质量 (15%)：正面评论比例 + 关键词密度
- 内容质量 (20%)：字幕摘要分析结果（深度分析时）
- 时效性 (10%)：发布时间衰减函数
- 信号冗余度 (5%)：跨多组关键词命中次数
"""

import math
import time
from dataclasses import dataclass, field

from .video_info import VideoDetail
from .comments import CommentAnalysis
from .contract import SubtitleResult


@dataclass
class ScoredVideo:
    """评分后的视频候选。"""
    video: VideoDetail
    total_score: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


# 默认权重（无深度内容分析时）
_DEFAULT_WEIGHTS = {
    "relevance": 0.30,
    "popularity": 0.20,
    "comment_quality": 0.15,
    "content_quality": 0.20,
    "freshness": 0.10,
    "signal_redundancy": 0.05,
}

# 无深度内容分析时的降级权重
_FALLBACK_WEIGHTS = {
    "relevance": 0.35,
    "popularity": 0.25,
    "comment_quality": 0.20,
    "content_quality": 0.00,
    "freshness": 0.15,
    "signal_redundancy": 0.05,
}


class RelevanceScorer:
    """多维度视频评分器。"""

    def __init__(self, weights: dict[str, float] | None = None):
        self._weights = weights or _DEFAULT_WEIGHTS

    def set_fallback_mode(self) -> None:
        """切换到降级模式（无深度内容分析时）。"""
        self._weights = _FALLBACK_WEIGHTS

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
            }

            total = sum(
                weight * breakdown[dim]
                for dim, weight in self._weights.items()
            )

            reasons = self._generate_reasons(video, breakdown)

            scored.append(ScoredVideo(
                video=video,
                total_score=round(total, 4),
                breakdown={k: round(v, 4) for k, v in breakdown.items()},
                reasons=reasons,
            ))

        # 过滤低分项 (score < 0.15) 并按得分降序排列
        scored = [s for s in scored if s.total_score >= 0.15]
        scored.sort(key=lambda s: s.total_score, reverse=True)
        return scored

    # ─── 各维度计算 ───

    def _compute_relevance(
        self, video: VideoDetail, keywords: list[str]
    ) -> float:
        """标题/描述/标签与关键词的匹配度。"""
        if not keywords:
            return 0.5  # 无关键词时给中性分数

        title_lower = video.title.lower()
        desc_lower = video.description.lower()
        tags_lower = " ".join(video.tags).lower()

        score = 0.0
        for kw in keywords:
            kw_lower = kw.lower()
            # 标题匹配权重最高（0.6）
            if kw_lower in title_lower:
                score += 0.6 / len(keywords)
                # 标题开头出现加分
                if title_lower.find(kw_lower) < len(title_lower) * 0.3:
                    score += 0.1 / len(keywords)
            # 标签匹配（0.25）
            if kw_lower in tags_lower:
                score += 0.25 / len(keywords)
            # 描述匹配（0.15）
            if kw_lower in desc_lower:
                score += 0.15 / len(keywords)

        return min(score, 1.0)

    def _compute_popularity(self, video: VideoDetail) -> float:
        """对数归一化的用户参与度得分。"""
        engagement = (
            video.play_count * 1.0
            + video.like_count * 2.0
            + video.coin_count * 3.0
            + video.favorite_count * 4.0
            + video.comment_count * 2.0
            + video.share_count * 3.0
        )
        if engagement <= 0:
            return 0.0
        # log10(1e8) ≈ 8，所以 /8 将 1e8 参与度归一化到 ~1.0
        return min(math.log10(engagement) / 8.0, 1.0)

    def _compute_comment_quality(
        self, comment_analysis: CommentAnalysis | None
    ) -> float:
        """评论质量得分。"""
        if comment_analysis is None:
            return 0.0

        # 正面比例 + 关键词密度 + 代表性评论数量
        positive_score = comment_analysis.positive_ratio
        keyword_score = min(
            sum(comment_analysis.mention_keywords.values()) / 10.0,
            1.0,
        )
        rep_score = min(
            len(comment_analysis.representative_comments) / 5.0,
            1.0,
        )

        return 0.5 * positive_score + 0.3 * keyword_score + 0.2 * rep_score

    def _compute_content_quality(
        self, subtitle_result: SubtitleResult | None
    ) -> float:
        """基于字幕摘要的内容质量得分。"""
        if subtitle_result is None or not subtitle_result.available:
            return 0.0
        if subtitle_result.content_quality_score is not None:
            return subtitle_result.content_quality_score
        # 有摘要但无质量分 -> 给中等分数（说明内容可提取）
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
        return (hit_count - 1) / 4.0  # 2→0.25, 3→0.5, 4→0.75

    def _generate_reasons(
        self, video: VideoDetail, breakdown: dict[str, float]
    ) -> list[str]:
        """生成人类可读的推荐理由。"""
        reasons = []

        if breakdown["relevance"] > 0.7:
            reasons.append("标题与需求高度匹配")
        if breakdown["popularity"] > 0.7:
            reasons.append(f"高热度视频（{video.play_count} 播放）")
        if breakdown["comment_quality"] > 0.6:
            reasons.append("评论区反馈质量较高")
        if breakdown["content_quality"] > 0.6:
            reasons.append("字幕内容质量良好")
        if breakdown["freshness"] > 0.8:
            reasons.append("较新发布的内容")
        elif breakdown["freshness"] < 0.3:
            reasons.append("发布时间较早但内容经典")

        if video.subtitle.has_subtitle:
            reasons.append("有字幕")
        if video.duration_seconds >= 600:  # >= 10 分钟
            reasons.append("内容深度较好（10分钟以上）")

        return reasons
