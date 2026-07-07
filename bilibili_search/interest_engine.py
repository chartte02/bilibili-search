"""兴趣评分增强器 — 4 策略评分。

借鉴 bilibili_learning_bot services/interest_engine.py。
"""

from dataclasses import dataclass
from .synonym_dict import resolve_synonym, get_all_variants
from .profile import UserProfile
from .video_info import VideoDetail


@dataclass
class InterestScore:
    """兴趣引擎对单个视频的评分。"""
    exact_match: float = 0.0         # 精确匹配得分 (0.0-0.4)
    synonym_match: float = 0.0       # 同义词匹配得分 (0.0-0.3)
    exploration: float = 0.0         # 探索奖励 (0.0-0.1)
    exclusion: float = 1.0           # 排除惩罚乘数 (0.0 或 1.0)
    total: float = 0.0               # 综合得分 (0.0-1.0)


class InterestEngine:
    """兴趣驱动评分引擎。"""

    def __init__(self, profile: UserProfile | None = None):
        self._profile = profile
        self._active = profile is not None

    def score_video(self, video: VideoDetail) -> InterestScore:
        """计算视频与用户画像的兴趣匹配度。

        策略：
        1. 精确匹配 (+0.4)：视频标签/标题直接命中用户高权重兴趣
        2. 同义词匹配 (+0.3)：通过同义词表间接匹配
        3. 探索加成 (+0.1)：对低权重领域偶尔推荐
        4. 排除惩罚 (×0)：命中 blacklist 或 dislikes

        Args:
            video: 视频详情

        Returns:
            InterestScore
        """
        if not self._active:
            return InterestScore(total=0.5)  # 中性分

        assert self._profile is not None
        top_interests = self._profile.get_top_interests(10)
        top_topics = {item.topic.lower() for item in top_interests if item.weight > 0.3}

        # 构建视频文本集合
        video_texts: list[str] = [video.title.lower()]
        video_texts.extend(t.lower() for t in video.tags)
        video_texts.append(video.description.lower()[:500])
        combined = " ".join(video_texts)

        # ─── 策略 1：精确匹配 ───
        exact_matches = 0
        for topic in top_topics:
            variants = get_all_variants(topic)
            for variant in variants:
                if variant.lower() in combined:
                    exact_matches += 1
                    break
        exact_score = min(0.4, exact_matches * 0.13) if top_topics else 0.0

        # ─── 策略 2：同义词匹配 ───
        synonym_matches = 0
        for topic in top_topics:
            canonical = resolve_synonym(topic)
            if canonical != topic and canonical.lower() in combined:
                synonym_matches += 1

        # 检查视频标签的规范形式
        for tag in video.tags:
            canonical = resolve_synonym(tag.lower())
            if canonical in top_topics and canonical.lower() != tag.lower():
                synonym_matches += 1

        synonym_score = min(0.3, synonym_matches * 0.1) if top_topics else 0.0

        # ─── 策略 3：探索加成 ───
        import random
        exploration_score = 0.0
        if random.random() < 0.1:  # 10% 概率
            # 视频标签中是否有用户画像中不存在的新话题
            new_tags = [
                t for t in video.tags
                if resolve_synonym(t.lower()) not in top_topics
                and t.lower() not in self._profile.interests
            ]
            if new_tags:
                exploration_score = 0.1

        # ─── 策略 4：排除惩罚 ───
        exclusion = 1.0
        # 检查 UP 主黑名单
        if str(video.mid) in self._profile.up_blacklist:
            exclusion = 0.0
        # 检查标签黑名单（从低权重兴趣中推断不喜欢的）
        for tag in video.tags:
            if tag.lower() in self._profile.interests:
                if self._profile.interests[tag.lower()].weight < 0.1:
                    exclusion = 0.0
                    break

        total = min(1.0, (exact_score + synonym_score + exploration_score) * exclusion)

        return InterestScore(
            exact_match=round(exact_score, 2),
            synonym_match=round(synonym_score, 2),
            exploration=round(exploration_score, 2),
            exclusion=exclusion,
            total=round(total, 2),
        )

    def score_batch(self, videos: list[VideoDetail]) -> list[InterestScore]:
        """批量评分。"""
        return [self.score_video(v) for v in videos]
