"""评分引擎测试。"""

import time
import pytest
from bilibili_search.ranker import RelevanceScorer, ScoredVideo
from bilibili_search.video_info import VideoDetail, SubtitleAvailability
from bilibili_search.comments import CommentAnalysis


def make_video(bvid="BVtest123", title="测试视频", **kwargs):
    """创建测试用 VideoDetail。"""
    defaults = {
        "bvid": bvid,
        "title": title,
        "description": "",
        "author": "测试UP",
        "duration_seconds": 600,
        "play_count": 10000,
        "like_count": 500,
        "coin_count": 100,
        "favorite_count": 300,
        "comment_count": 50,
        "share_count": 20,
        "pubdate": int(time.time()) - 86400 * 30,
        "tags": [],
    }
    defaults.update(kwargs)
    defaults.setdefault("subtitle", SubtitleAvailability())
    return VideoDetail(**defaults)


def test_relevance_high_match():
    scorer = RelevanceScorer()
    video = make_video(
        title="高等数学期末考试复习 知识点精讲",
        tags=["高等数学", "期末", "复习"],
    )
    score = scorer._compute_relevance(video, ["高等数学", "期末", "复习"])
    assert score > 0.7


def test_relevance_no_match():
    scorer = RelevanceScorer()
    video = make_video(
        title="今天去吃火锅vlog",
        tags=["日常", "vlog"],
    )
    score = scorer._compute_relevance(video, ["高等数学", "期末考试"])
    assert score == 0.0


def test_popularity_log_scale():
    scorer = RelevanceScorer()
    low = make_video(play_count=100, like_count=5, coin_count=0,
                      favorite_count=0, comment_count=2, share_count=0)
    high = make_video(play_count=10000000, like_count=500000, coin_count=100000,
                       favorite_count=200000, comment_count=50000, share_count=100000)
    assert scorer._compute_popularity(low) < scorer._compute_popularity(high)


def test_freshness_recent():
    scorer = RelevanceScorer()
    video = make_video(pubdate=int(time.time()) - 86400)  # 1 天前
    assert scorer._compute_freshness(video) >= 0.99


def test_freshness_old():
    scorer = RelevanceScorer()
    video = make_video(pubdate=int(time.time()) - 86400 * 800)  # 800 天前
    assert scorer._compute_freshness(video) < 0.3


def test_signal_redundancy():
    scorer = RelevanceScorer()
    assert scorer._compute_signal_redundancy(1) == 0.0
    assert scorer._compute_signal_redundancy(3) == 0.5
    assert scorer._compute_signal_redundancy(5) == 1.0


def test_score_candidates():
    scorer = RelevanceScorer()
    v1 = make_video("BV1", "高等数学 期末 复习 知识点 精讲",
                    play_count=500000, like_count=20000,
                    tags=["高等数学", "期末", "复习"])
    v2 = make_video("BV2", "高数 零基础 入门",
                    play_count=100000, like_count=5000,
                    tags=["高数", "入门"])

    keywords = ["高等数学", "期末", "复习", "知识点"]
    scored = scorer.score([v1, v2], keywords=keywords)

    assert len(scored) == 2
    assert scored[0].video.bvid == "BV1"  # v1 应该排第一（更相关）
    assert scored[0].total_score > scored[1].total_score


def test_comment_quality_with_analysis():
    scorer = RelevanceScorer()
    ca = CommentAnalysis(
        positive_ratio=0.8,
        mention_keywords={"期末": 5, "高数": 3},
        representative_comments=["讲得很清楚", "期末复习必备"],
    )
    score = scorer._compute_comment_quality(ca)
    assert score > 0.5
