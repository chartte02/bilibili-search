"""用户画像引擎 — 兴趣向量、指数衰减、持久化。

借鉴 bilibili_learning_bot persona/psycho.py 的设计。
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Interest:
    """单个兴趣条目。"""
    topic: str                          # 规范化主题词
    weight: float                       # 当前权重 (0.0-1.0)
    decay_rate: float = 0.05            # 每次衰减 5%
    boost_rate: float = 0.15            # 每次提升 15%
    last_touched: float = field(default_factory=time.time)
    source: str = "query"               # "query" | "feedback" | "manual"
    occurrences: int = 1                # 与该主题交互的次数


@dataclass
class ContentPreference:
    """内容风格偏好。"""
    style_tags: dict[str, float] = field(default_factory=dict)
    preferred_duration: str = ""         # "short" | "medium" | "long" | ""
    difficulty: str = ""                 # "beginner" | "intermediate" | "advanced" | ""
    presentation: str = ""               # "板书" | "PPT" | "实操" | ""


@dataclass
class UserProfile:
    """完整的用户画像。"""
    interests: dict[str, Interest] = field(default_factory=dict)
    content_prefs: ContentPreference = field(default_factory=ContentPreference)
    up_whitelist: dict[str, float] = field(default_factory=dict)   # mid -> weight
    up_blacklist: set[str] = field(default_factory=set)
    favorite_bvids: set[str] = field(default_factory=set)
    preferred_tags: dict[str, float] = field(default_factory=dict)
    search_history: list[dict] = field(default_factory=list)        # 最近 N 次搜索
    version: str = "1.0.0"

    def update_from_query(self, topics: list[str]) -> None:
        """从搜索 query 中提取兴趣信号，提升对应兴趣权重。

        Args:
            topics: 从 query 中识别出的规范主题词列表
        """
        now = time.time()
        for topic in topics:
            if topic in self.interests:
                item = self.interests[topic]
                item.weight = min(1.0, item.weight + item.boost_rate)
                item.last_touched = now
                item.occurrences += 1
            else:
                self.interests[topic] = Interest(
                    topic=topic,
                    weight=0.5,  # 新兴趣初始权重
                    last_touched=now,
                    source="query",
                    occurrences=1,
                )

    def update_from_feedback(
        self,
        bvid: str,
        rating: float,
        matched_interests: list[str] | None = None,
    ) -> None:
        """从用户反馈更新画像。

        Args:
            bvid: 视频 BV 号
            rating: 用户评分 (0.0=踩, 0.5=跳过, 1.0=喜欢/收藏)
            matched_interests: 该视频匹配的兴趣主题
        """
        now = time.time()
        if rating >= 0.8 and matched_interests:
            # 正向反馈 → 提升相关兴趣
            for topic in matched_interests:
                if topic in self.interests:
                    item = self.interests[topic]
                    item.weight = min(1.0, item.weight + 0.1)
                    item.last_touched = now
                    item.source = "feedback"
        elif rating <= 0.2:
            # 负向反馈 → 降低相关兴趣
            for topic in (matched_interests or []):
                if topic in self.interests:
                    item = self.interests[topic]
                    item.weight = max(0.1, item.weight - 0.2)

        if rating >= 0.8:
            self.favorite_bvids.add(bvid)

    def decay_all(self) -> None:
        """对所有兴趣应用指数衰减。长时间未接触的兴趣逐渐淡出。"""
        now = time.time()
        dead_topics: list[str] = []
        for topic, item in self.interests.items():
            days_since = (now - item.last_touched) / 86400
            if days_since > 7:
                # 每超过 7 天衰减 5%
                decay_cycles = int(days_since / 7)
                for _ in range(decay_cycles):
                    item.weight *= (1 - item.decay_rate)
                item.last_touched = now
            if item.weight < 0.05:
                dead_topics.append(topic)
        for topic in dead_topics:
            del self.interests[topic]

    def get_top_interests(self, n: int = 10) -> list[Interest]:
        """获取权重最高的 N 个兴趣。"""
        sorted_items = sorted(
            self.interests.values(),
            key=lambda x: x.weight * (1 + 0.1 * x.occurrences),
            reverse=True,
        )
        return sorted_items[:n]

    def save(self, path: Path) -> None:
        """原子写入用户画像 JSON。"""
        data = {
            "interests": {
                k: {
                    "topic": v.topic,
                    "weight": v.weight,
                    "decay_rate": v.decay_rate,
                    "boost_rate": v.boost_rate,
                    "last_touched": v.last_touched,
                    "source": v.source,
                    "occurrences": v.occurrences,
                }
                for k, v in self.interests.items()
            },
            "content_prefs": {
                "style_tags": self.content_prefs.style_tags,
                "preferred_duration": self.content_prefs.preferred_duration,
                "difficulty": self.content_prefs.difficulty,
                "presentation": self.content_prefs.presentation,
            },
            "up_whitelist": self.up_whitelist,
            "up_blacklist": list(self.up_blacklist),
            "favorite_bvids": list(self.favorite_bvids)[-100:],  # 只保留最近 100
            "preferred_tags": self.preferred_tags,
            "search_history": self.search_history[-50:],          # 只保留最近 50 次
            "version": self.version,
        }
        tmp_path = path.with_suffix(".tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(path)  # 原子替换

    @classmethod
    def load(cls, path: Path) -> "UserProfile":
        """从 JSON 加载用户画像。损坏文件优雅降级为空画像。"""
        if not path.exists():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return cls()

        interests = {}
        for k, v in data.get("interests", {}).items():
            interests[k] = Interest(
                topic=v.get("topic", k),
                weight=v.get("weight", 0.5),
                decay_rate=v.get("decay_rate", 0.05),
                boost_rate=v.get("boost_rate", 0.15),
                last_touched=v.get("last_touched", time.time()),
                source=v.get("source", "query"),
                occurrences=v.get("occurrences", 1),
            )

        cp_data = data.get("content_prefs", {})
        content_prefs = ContentPreference(
            style_tags=cp_data.get("style_tags", {}),
            preferred_duration=cp_data.get("preferred_duration", ""),
            difficulty=cp_data.get("difficulty", ""),
            presentation=cp_data.get("presentation", ""),
        )

        return cls(
            interests=interests,
            content_prefs=content_prefs,
            up_whitelist=data.get("up_whitelist", {}),
            up_blacklist=set(data.get("up_blacklist", [])),
            favorite_bvids=set(data.get("favorite_bvids", [])),
            preferred_tags=data.get("preferred_tags", {}),
            search_history=data.get("search_history", [])[-50:],
            version=data.get("version", "1.0.0"),
        )
