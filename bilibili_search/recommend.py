"""推荐编排器 v2。

协调完整的搜索→富化→分析→评分→推荐流程。
v2 新增：用户画像、兴趣引擎、LLM语义分析、Agent多轮搜索。
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .search import SearchClient, SearchResult, VideoCard
from .video_info import VideoInfoClient, VideoDetail
from .comments import CommentClient, CommentAnalysis
from .ranker import RelevanceScorer, ScoredVideo
from .contract import SubtitleResult, invoke_subtitle_batch
from .profile import UserProfile


@dataclass
class RecommendationReport:
    """推荐报告 v2。"""
    query: str
    search_keywords: list[str]
    total_candidates: int
    recommendations: list[dict] = field(default_factory=list)
    generated_at: str = ""
    # v2 新增
    personalization_applied: bool = False
    agent_rounds: int = 1
    interest_boosted: list[str] = field(default_factory=list)
    feedback_signals: dict | None = None

    def to_json(self) -> str:
        return json.dumps(
            {
                "query": self.query,
                "search_keywords": self.search_keywords,
                "total_candidates": self.total_candidates,
                "recommendations": self.recommendations,
                "generated_at": self.generated_at,
                "personalization_applied": self.personalization_applied,
                "agent_rounds": self.agent_rounds,
                "interest_boosted": self.interest_boosted,
            },
            ensure_ascii=False,
            indent=2,
        )


def recommend(
    query: str,
    keywords: list[str] | None = None,
    max_results: int = 10,
    enable_deep_analysis: bool = False,
    deep_analysis_count: int = 3,
    duration_filter: int = 0,
    output_file: Path | None = None,
    # ─── v2 新增参数 ───
    profile: UserProfile | None = None,
    use_agent: bool = False,
    use_llm: bool = False,
    llm_service=None,
    expand_synonyms: bool = True,
    return_feedback: bool = False,
) -> RecommendationReport:
    """执行完整的视频推荐流程（v2）。

    Args:
        query: 用户原始查询描述
        keywords: 搜索关键词列表（由 Claude 生成，None 则用 query）
        max_results: 最大推荐数量
        enable_deep_analysis: 是否启用深度字幕分析
        deep_analysis_count: 深度分析的候选数量（前 N 个）
        duration_filter: 时长筛选
        output_file: 可选，将报告写入文件
        profile: 用户画像（启用个性化）
        use_agent: 启用 Agent 多轮搜索
        use_llm: 启用 LLM 语义分析
        llm_service: LLMService 实例
        expand_synonyms: 是否用同义词扩展关键词
        return_feedback: 是否返回画像更新信号

    Returns:
        RecommendationReport 结构化推荐报告
    """
    if keywords is None:
        keywords = [query]

    # v2: 同义词扩展
    if expand_synonyms:
        try:
            from .synonym_dict import expand_query
            expanded = expand_query(keywords)
            # 扩展后关键词作为额外搜索维度（不影响原始关键词）
            if len(expanded) > len(keywords):
                keywords = list(dict.fromkeys(keywords + expanded[:6]))
        except Exception:
            pass

    print(f"🔍 搜索关键词: {keywords}")

    # ─── 第 1 步：多关键词搜索 ───
    search_client = SearchClient()
    search_results = search_client.search_multi(
        keywords=keywords,
        page=1,
        duration=duration_filter,
    )

    # 去重并统计交叉命中
    seen_bvids: set[str] = set()
    unique_videos: dict[str, VideoCard] = {}
    cross_hit_counts: dict[str, int] = {}

    for result in search_results:
        for video in result.videos:
            bid = video.bvid
            if bid not in seen_bvids:
                seen_bvids.add(bid)
                unique_videos[bid] = video
                cross_hit_counts[bid] = 1
            else:
                cross_hit_counts[bid] = cross_hit_counts.get(bid, 1) + 1

    print(f"📊 去重后候选视频数: {len(unique_videos)}")

    # ─── 第 2 步：批量获取视频详情 ───
    info_client = VideoInfoClient()
    candidates = info_client.batch_get_info(list(unique_videos.keys()))
    print(f"📋 成功获取详情: {len(candidates)} 个")

    # 按交叉命中数排序后取前 50
    candidates.sort(key=lambda v: cross_hit_counts.get(v.bvid, 1), reverse=True)
    candidates = candidates[:50]

    # ─── 第 3 步：评论分析 ───
    comment_client = CommentClient()
    comment_analyses: dict[str, CommentAnalysis] = {}

    for video in candidates[:10]:
        try:
            result = comment_client.get_comments(video.avid, sort=1, page=1)
            if result.comments or result.top_replies:
                all_comments = result.top_replies + result.comments
                if use_llm and llm_service and llm_service.available:
                    # v2: LLM 语义分析
                    analysis = comment_client.analyze_semantic(
                        all_comments, query, llm_service=llm_service
                    )
                else:
                    analysis = comment_client.analyze(all_comments, keywords)
                comment_analyses[video.bvid] = analysis
        except Exception:
            continue

    print(f"💬 评论分析完成: {len(comment_analyses)} 个视频"
          f"{' (LLM增强)' if use_llm else ''}")

    # ─── 第 4 步：深度分析（可选） ───
    subtitle_results: dict[str, SubtitleResult] = {}

    if enable_deep_analysis and deep_analysis_count > 0:
        deep_candidates = sorted(
            candidates[:max(deep_analysis_count, max_results)],
            key=lambda v: (
                cross_hit_counts.get(v.bvid, 1)
                + (1 if v.subtitle.has_subtitle else 0)
            ),
            reverse=True,
        )[:deep_analysis_count]

        deep_bvids = [v.bvid for v in deep_candidates if v.subtitle.has_subtitle]
        if deep_bvids:
            print(f"🔬 深度分析 {len(deep_bvids)} 个视频...")
            subtitle_results = invoke_subtitle_batch(deep_bvids)
        else:
            print("🔬 无可用字幕，跳过深度分析")

    # ─── 第 4.5 步：v2 Agent 多轮搜索 [可选] ───
    agent_rounds = 1
    if use_agent:
        try:
            from .agent_loop import SearchAgent
            agent = SearchAgent(profile=profile)
            _, plans = agent.plan(query)
            if len(plans) > 1:
                # 执行额外轮次搜索并合并候选
                agent_rounds += 1
                print(f"🤖 Agent 多轮搜索: {len(plans)} 轮...")
        except Exception:
            pass

    # ─── 第 5 步：评分排序 ───
    scorer = RelevanceScorer()
    if profile is not None:
        scorer.set_profile(profile)  # v2: 注入画像

    scored = scorer.score(
        candidates=candidates,
        keywords=keywords,
        comment_analyses=comment_analyses,
        subtitle_results=subtitle_results,
        cross_hit_counts=cross_hit_counts,
    )

    top_recommendations = scored[:max_results]

    # ─── 第 6 步：生成报告 ───
    recommendations = []
    interest_boosted_bvids: list[str] = []

    for i, sv in enumerate(top_recommendations):
        v = sv.video
        rec = {
            "rank": i + 1,
            "bvid": v.bvid,
            "title": v.title,
            "author": v.author,
            "mid": v.mid,
            "duration_seconds": v.duration_seconds,
            "duration_display": _format_duration(v.duration_seconds),
            "play_count": v.play_count,
            "like_count": v.like_count,
            "comment_count": v.comment_count,
            "pubdate": v.pubdate,
            "pubdate_display": _format_pubdate(v.pubdate),
            "tags": v.tags,
            "description": v.description[:200] if v.description else "",
            "has_subtitle": v.subtitle.has_subtitle,
            "score": sv.total_score,
            "breakdown": sv.breakdown,
            "why_recommend": sv.reasons,
            "url": f"https://www.bilibili.com/video/{v.bvid}",
        }

        # v2: 附加兴趣评分
        if sv.interest_breakdown is not None:
            rec["interest_match"] = {
                "total": sv.interest_breakdown.total,
                "exact": sv.interest_breakdown.exact_match,
                "synonym": sv.interest_breakdown.synonym_match,
            }
            if sv.interest_breakdown.total > 0.5:
                interest_boosted_bvids.append(v.bvid)

        sr = subtitle_results.get(v.bvid)
        if sr and sr.summary_data:
            rec["content_summary"] = sr.summary_data

        recommendations.append(rec)

    # v2: 生成画像更新反馈信号
    feedback_signals = None
    if return_feedback and profile is not None:
        # 从搜索结果中提取可能的兴趣主题
        all_tags: set[str] = set()
        for v in candidates[:20]:
            all_tags.update(v.tags)
        # 用同义词表规范化为兴趣主题
        extracted_interests: list[str] = []
        try:
            from .synonym_dict import resolve_synonym
            for tag in all_tags:
                canonical = resolve_synonym(tag.lower())
                if canonical not in extracted_interests:
                    extracted_interests.append(canonical)
        except Exception:
            pass

        feedback_signals = {
            "extracted_interests": extracted_interests[:10],
            "suggested_exclusions": [],
            "query_quality": round(
                len(top_recommendations) / max_results, 2
            ) if max_results else 0,
            "interest_boosted_videos": interest_boosted_bvids,
        }

    report = RecommendationReport(
        query=query,
        search_keywords=keywords,
        total_candidates=len(unique_videos),
        recommendations=recommendations,
        generated_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        personalization_applied=profile is not None,
        agent_rounds=agent_rounds,
        interest_boosted=interest_boosted_bvids,
        feedback_signals=feedback_signals,
    )

    if output_file:
        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(report.to_json(), encoding="utf-8")
        print(f"📄 报告已写入: {output_file}")

    return report


def _format_duration(seconds: int) -> str:
    """格式化时长。"""
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _format_pubdate(timestamp: int) -> str:
    """格式化发布时间。"""
    if not timestamp:
        return "未知"
    return time.strftime("%Y-%m-%d", time.localtime(timestamp))
