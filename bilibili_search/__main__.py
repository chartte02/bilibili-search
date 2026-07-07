"""CLI 入口点 v2。

用法:
    pixi run python -m bilibili_search search "<关键词>" [--json]
    pixi run python -m bilibili_search info <bvid> [--json]
    pixi run python -m bilibili_search comments <bvid> [--json]
    pixi run python -m bilibili_search recommend "<描述>" [--profile] [--use-llm] [--json]
    pixi run python -m bilibili_search agent-search "<描述>" [--json]
    pixi run python -m bilibili_search profile [--json]
    pixi run python -m bilibili_search --check
"""

import argparse
import json
import sys
from pathlib import Path

# 修复 Windows 控制台编码问题
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from .search import SearchClient
from .video_info import VideoInfoClient
from .comments import CommentClient
from .recommend import recommend
from .errors import BilibiliSearchError

# 默认画像路径
PROFILE_PATH = Path.home() / ".claude" / "bilibili_profile.json"


def _json_output(obj) -> str:
    """将对象序列化为 JSON 字符串。"""
    if hasattr(obj, "to_json"):
        return obj.to_json()
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def _load_profile(args) -> "UserProfile | None":
    """根据 CLI 参数加载用户画像。"""
    from .profile import UserProfile
    profile_path = Path(args.profile) if hasattr(args, 'profile') and args.profile else PROFILE_PATH
    try:
        return UserProfile.load(profile_path)
    except Exception:
        return None


def _create_llm_service(args):
    """根据 CLI 参数创建 LLMService。"""
    model = getattr(args, 'model', 'gpt-4o-mini')
    api_key = getattr(args, 'api_key', None)
    api_base = getattr(args, 'api_base', None)
    try:
        from .llm_service import LLMService
        return LLMService(api_key=api_key, base_url=api_base, model=model)
    except Exception:
        return None


def cmd_check() -> int:
    """环境检查。"""
    import sys as _sys

    print("=== bilibili-search v2 环境检查 ===\n")

    # Python 版本
    py_ver = f"{_sys.version_info.major}.{_sys.version_info.minor}.{_sys.version_info.micro}"
    ok = _sys.version_info >= (3, 11)
    status = "✅" if ok else "❌"
    print(f"{status} Python 版本: {py_ver} (需要 >= 3.11)")

    # 网络
    import urllib.request
    try:
        req = urllib.request.Request(
            "https://api.bilibili.com/x/web-interface/nav",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        print("✅ 网络连接: 正常 (api.bilibili.com 可达)")
    except Exception as e:
        print(f"❌ 网络连接: 失败 ({e})")

    # bilibili-subtitle
    from .contract import _find_subtitle_skill_dir
    sub_dir = _find_subtitle_skill_dir()
    if sub_dir:
        print(f"✅ bilibili-subtitle: 已安装 ({sub_dir})")
    else:
        print("⚠️  bilibili-subtitle: 未安装 (深度内容分析不可用)")

    # v2: LLM 可用性
    try:
        from .llm_service import LLMService
        svc = LLMService()
        if svc.available:
            print("✅ LLM 服务: 可用 (OpenAI SDK)")
        else:
            print("⚠️  LLM 服务: SDK 加载失败，将使用降级模式")
    except Exception as e:
        print(f"⚠️  LLM 服务: 不可用 ({e})，将使用降级模式")

    # v2: 用户画像
    if PROFILE_PATH.exists():
        print(f"✅ 用户画像: 已存在 ({PROFILE_PATH})")
    else:
        print(f"📝 用户画像: 尚未创建 (首次使用 --profile 时自动创建)")

    # 缓存目录
    cache_dir = Path.home() / ".cache" / "bilibili-search"
    print(f"📁 缓存目录: {cache_dir}")

    print("\n=== 检查完成 ===")
    return 0


def cmd_search(args) -> int:
    """执行视频搜索。"""
    client = SearchClient()
    result = client.search(
        keyword=args.keyword,
        page=args.page,
        order=args.order,
        duration=args.duration,
        tids=args.tids,
    )

    print(f"搜索: \"{result.keyword}\" — 共 {result.total_results} 个结果")
    print(f"当前页: {result.page}, 返回: {len(result.videos)} 条")
    print()

    for i, v in enumerate(result.videos, 1):
        print(f"{i:2d}. [{v.duration}] {v.title}")
        mid_str = f" | UID:{v.mid}" if v.mid else ""
        print(f"    BV:{v.bvid}{mid_str} | UP:{v.author} | 播放:{v.play_count} | 弹幕:{v.danmaku_count}")
        if v.tag:
            print(f"    标签: {v.tag}")
        print()

    return 0


def cmd_info(args) -> int:
    """获取视频详情。"""
    client = VideoInfoClient()
    detail = client.get_video_info(args.bvid)

    if args.json_output:
        print(_json_output(detail))
        return 0

    print(f"📺 {detail.title}")
    print(f"   BV: {detail.bvid}  |  UP: {detail.author}(UID:{detail.mid})  | 时长: {detail.duration_seconds}s")
    print(f"   播放: {detail.play_count}  |  点赞: {detail.like_count}  |  投币: {detail.coin_count}")
    print(f"   收藏: {detail.favorite_count}  |  评论: {detail.comment_count}  |  分享: {detail.share_count}")
    print(f"   标签: {', '.join(detail.tags) if detail.tags else '无'}")
    print(f"   字幕: {'✅ 有' if detail.subtitle.has_subtitle else '❌ 无'} "
          f"{detail.subtitle.languages if detail.subtitle.has_subtitle else ''}")
    if detail.subtitle_text:
        print(f"   字幕文本: {detail.subtitle_text[:100]}...")
    if detail.description:
        desc = detail.description[:200] + "..." if len(detail.description) > 200 else detail.description
        print(f"   简介: {desc}")
    if len(detail.pages) > 1:
        print(f"   分P: {len(detail.pages)} 集")

    return 0


def cmd_comments(args) -> int:
    """获取视频评论。"""
    info_client = VideoInfoClient()
    detail = info_client.get_video_info(args.bvid)

    client = CommentClient()
    result = client.get_comments(
        oid=detail.avid,
        sort=args.sort,
        page=args.page,
        page_size=args.max_count,
    )

    if args.json_output:
        print(_json_output(result))
        return 0

    print(f"💬 {detail.title} — 评论 ({result.total_count} 条)")
    print()

    all_comments = result.top_replies + result.comments
    for i, c in enumerate(all_comments[:args.max_count], 1):
        print(f"{i:2d}. [{c.member_name} Lv{c.member_level}] "
              f"👍{c.like_count} 💬{c.reply_count}")
        content = c.content[:100] + "..." if len(c.content) > 100 else c.content
        print(f"    {content}")
        print()

    return 0


def cmd_recommend(args) -> int:
    """执行完整推荐流程（v2 增强）。"""
    if args.keywords:
        keywords = [k.strip() for k in args.keywords.split(",")]
    else:
        keywords = [args.query]

    # v2: 可选加载 profile 和 LLM
    profile = _load_profile(args) if getattr(args, 'profile', False) else None
    llm_service = _create_llm_service(args) if getattr(args, 'use_llm', False) else None

    report = recommend(
        query=args.query,
        keywords=keywords,
        max_results=args.max_results,
        enable_deep_analysis=args.deep > 0,
        deep_analysis_count=args.deep,
        duration_filter=args.duration,
        output_file=Path(args.output) if args.output else None,
        profile=profile,
        use_agent=getattr(args, 'use_agent', False),
        use_llm=llm_service is not None,
        llm_service=llm_service,
        return_feedback=profile is not None,
    )

    if args.json_output:
        print(report.to_json())
        return 0

    personalized = "🎯 个性化" if report.personalization_applied else "📊 常规"
    print(f"\n{personalized} 推荐结果: \"{report.query}\"")
    print(f"   搜索关键词: {report.search_keywords}")
    print(f"   候选视频: {report.total_candidates} → 推荐: {len(report.recommendations)} 个")
    if report.interest_boosted:
        print(f"   兴趣增强: {len(report.interest_boosted)} 个视频")
    print()

    for rec in report.recommendations:
        print(f"#{rec['rank']} [{rec['duration_display']}] {rec['title']}")
        print(f"   UP: {rec['author']}  |  播放: {rec['play_count']}  |  👍: {rec['like_count']}")
        print(f"   得分: {rec['score']:.2f}  |  字幕: {'✅' if rec['has_subtitle'] else '❌'}")
        print(f"   链接: {rec['url']}")
        if rec.get("interest_match"):
            im = rec["interest_match"]
            print(f"   兴趣匹配: {im['total']:.2f} (精确:{im['exact']:.2f} 同义词:{im['synonym']:.2f})")
        if rec.get("why_recommend"):
            print(f"   理由: {', '.join(rec['why_recommend'])}")
        if rec.get("content_summary"):
            summary = rec["content_summary"]
            if isinstance(summary, dict) and summary.get("key_points"):
                print(f"   内容要点: {', '.join(summary['key_points'][:3])}")
        print()

    # v2: 显示画像更新提示
    if report.feedback_signals:
        interests = report.feedback_signals.get("extracted_interests", [])
        if interests:
            print(f"🧠 已识别兴趣: {', '.join(interests[:5])}")

    return 0


def cmd_agent_search(args) -> int:
    """v2: Agent 多轮搜索。"""
    from .agent_loop import SearchAgent
    from .profile import UserProfile

    profile = _load_profile(args) if getattr(args, 'profile', False) else None
    agent = SearchAgent(profile=profile)

    _, plans = agent.plan(args.query)
    print(f"🤖 Agent 搜索计划: {len(plans)} 轮")
    for i, plan in enumerate(plans):
        print(f"   第{i+1}轮: {plan.keywords[:4]}...")

    rounds, summary = agent.search(
        args.query,
        max_rounds=getattr(args, 'max_rounds', 3),
    )

    if args.json_output:
        result = {
            "query": args.query,
            "summary": summary,
            "rounds": [{"plan": r.plan.keywords, "insights": r.insights} for r in rounds],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    for i, r in enumerate(rounds):
        print(f"\n--- 第 {i+1}/{len(plans)} 轮 ---")
        print(f"    关键词: {r.plan.keywords}")
        print(f"    {r.insights}")

    print(f"\n📊 汇总: {summary['successful_rounds']}/{summary['total_rounds']} 轮成功, "
          f"去重视频 {summary['unique_videos_seen']} 个")
    return 0


def cmd_profile(args) -> int:
    """v2: 查看/管理用户画像。"""
    from .profile import UserProfile

    profile_path = Path(args.file) if hasattr(args, 'file') and args.file else PROFILE_PATH
    profile = UserProfile.load(profile_path)

    if args.json_output:
        data = {
            "interests": {
                k: {"weight": v.weight, "occurrences": v.occurrences, "source": v.source}
                for k, v in profile.interests.items()
            },
            "top_interests": [i.topic for i in profile.get_top_interests(10)],
            "total_searches": len(profile.search_history),
            "favorites": len(profile.favorite_bvids),
            "version": profile.version,
        }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    print(f"🧠 用户画像 ({profile_path})")
    print(f"   版本: {profile.version}  |  收藏视频: {len(profile.favorite_bvids)}")
    print()

    top = profile.get_top_interests(10)
    if top:
        print("   🔥 Top 兴趣:")
        for i, item in enumerate(top, 1):
            bar = "█" * int(item.weight * 20)
            print(f"   {i:2d}. {item.topic:<20s} {bar} {item.weight:.2f} ({item.occurrences}次)")
    else:
        print("   📝 尚无兴趣数据，使用 --profile 选项开始积累")
    print()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bilibili-search",
        description="Bilibili 视频搜索与智能推荐 v2",
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # --check
    parser.add_argument("--check", action="store_true", help="环境检查")

    # 全局 LLM 选项
    parser.add_argument("--model", default="gpt-4o-mini", help="LLM 模型名称")
    parser.add_argument("--api-key", help="OpenAI API Key")
    parser.add_argument("--api-base", help="OpenAI API Base URL")

    # search
    p_search = subparsers.add_parser("search", help="搜索视频")
    p_search.add_argument("keyword", help="搜索关键词")
    p_search.add_argument("--page", "-p", type=int, default=1)
    p_search.add_argument("--order", default="totalrank",
                          choices=["totalrank", "click", "pubdate", "dm", "stow"])
    p_search.add_argument("--duration", "-d", type=int, default=0, choices=[0, 1, 2, 3, 4])
    p_search.add_argument("--tids", type=int, default=0, help="分区 ID")
    p_search.add_argument("--json", "--json-output", dest="json_output",
                          action="store_true", help="JSON 输出")

    # info
    p_info = subparsers.add_parser("info", help="获取视频详情")
    p_info.add_argument("bvid", help="视频 BV 号")
    p_info.add_argument("--json", "--json-output", dest="json_output",
                        action="store_true", help="JSON 输出")

    # comments
    p_comments = subparsers.add_parser("comments", help="获取视频评论")
    p_comments.add_argument("bvid", help="视频 BV 号")
    p_comments.add_argument("--sort", type=int, default=1, choices=[0, 1],
                            help="排序: 0=时间, 1=热度")
    p_comments.add_argument("--page", type=int, default=1)
    p_comments.add_argument("--max", dest="max_count", type=int, default=20)
    p_comments.add_argument("--json", "--json-output", dest="json_output",
                            action="store_true", help="JSON 输出")

    # recommend (v2增强)
    p_rec = subparsers.add_parser("recommend", help="智能推荐视频")
    p_rec.add_argument("query", help="需求描述")
    p_rec.add_argument("--keywords", "-k", help="搜索关键词（逗号分隔）")
    p_rec.add_argument("--max-results", "-n", type=int, default=10)
    p_rec.add_argument("--deep", type=int, default=0,
                       help="深度分析前 N 个候选（需 bilibili-subtitle）")
    p_rec.add_argument("--duration", "-d", type=int, default=0, choices=[0, 1, 2, 3, 4])
    p_rec.add_argument("--output", "-o", help="输出报告文件路径")
    p_rec.add_argument("--json", "--json-output", dest="json_output",
                        action="store_true", help="JSON 输出")
    # v2 新增
    p_rec.add_argument("--profile", action="store_true", help="启用个性化推荐（基于用户画像）")
    p_rec.add_argument("--use-agent", action="store_true", help="启用 Agent 多轮搜索")
    p_rec.add_argument("--use-llm", action="store_true", help="启用 LLM 语义分析")

    # v2 新子命令: agent-search
    p_agent = subparsers.add_parser("agent-search", help="Agent 多轮搜索")
    p_agent.add_argument("query", help="需求描述")
    p_agent.add_argument("--max-rounds", type=int, default=3, help="最大搜索轮数")
    p_agent.add_argument("--profile", action="store_true", help="启用个性化")
    p_agent.add_argument("--json", "--json-output", dest="json_output",
                         action="store_true", help="JSON 输出")

    # v2 新子命令: profile
    p_profile = subparsers.add_parser("profile", help="查看/管理用户画像")
    p_profile.add_argument("--file", help="画像文件路径（默认 ~/.claude/bilibili_profile.json）")
    p_profile.add_argument("--json", "--json-output", dest="json_output",
                           action="store_true", help="JSON 输出")

    args = parser.parse_args()

    if args.check:
        return cmd_check()

    if args.command == "search":
        return cmd_search(args)
    elif args.command == "info":
        return cmd_info(args)
    elif args.command == "comments":
        return cmd_comments(args)
    elif args.command == "recommend":
        return cmd_recommend(args)
    elif args.command == "agent-search":
        return cmd_agent_search(args)
    elif args.command == "profile":
        return cmd_profile(args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BilibiliSearchError as e:
        print(f"❌ [{e.error_info.code}] {e.error_info.message}", file=sys.stderr)
        if e.detail:
            print(f"   详情: {e.detail}", file=sys.stderr)
        print(f"   💡 {e.error_info.hint}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n⏹️  已取消")
        sys.exit(130)
