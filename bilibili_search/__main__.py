"""CLI 入口点。

用法：
    pixi run python -m bilibili_search search "<关键词>" [--json]
    pixi run python -m bilibili_search info <bvid> [--json]
    pixi run python -m bilibili_search comments <bvid> [--json]
    pixi run python -m bilibili_search recommend "<描述>" [--json]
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


def _json_output(obj) -> str:
    """将对象序列化为 JSON 字符串。"""
    if hasattr(obj, "to_json"):
        return obj.to_json()
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def cmd_check() -> int:
    """环境检查。"""
    import sys as _sys

    print("=== bilibili-search 环境检查 ===\n")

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

    # bilibili-subtitle 可用性
    from .contract import _find_subtitle_skill_dir
    sub_dir = _find_subtitle_skill_dir()
    if sub_dir:
        print(f"✅ bilibili-subtitle: 已安装 ({sub_dir})")
    else:
        print("⚠️  bilibili-subtitle: 未安装 (深度内容分析不可用)")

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
        print(f"    BV:{v.bvid} | UP:{v.author} | 播放:{v.play_count} | 弹幕:{v.danmaku_count}")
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
    print(f"   BV: {detail.bvid}  |  UP: {detail.author}  | 时长: {detail.duration_seconds}s")
    print(f"   播放: {detail.play_count}  |  点赞: {detail.like_count}  |  投币: {detail.coin_count}")
    print(f"   收藏: {detail.favorite_count}  |  评论: {detail.comment_count}  |  分享: {detail.share_count}")
    print(f"   标签: {', '.join(detail.tags) if detail.tags else '无'}")
    print(f"   字幕: {'✅ 有' if detail.subtitle.has_subtitle else '❌ 无'} "
          f"{detail.subtitle.languages if detail.subtitle.has_subtitle else ''}")
    if detail.description:
        desc = detail.description[:200] + "..." if len(detail.description) > 200 else detail.description
        print(f"   简介: {desc}")
    if len(detail.pages) > 1:
        print(f"   分P: {len(detail.pages)} 集")
        for p in detail.pages[:5]:
            print(f"      P{p.page}: {p.title} ({p.duration_seconds}s)")

    return 0


def cmd_comments(args) -> int:
    """获取视频评论。"""
    # 先获取 avid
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
    """执行完整推荐流程。"""
    if args.keywords:
        keywords = [k.strip() for k in args.keywords.split(",")]
    else:
        keywords = [args.query]

    report = recommend(
        query=args.query,
        keywords=keywords,
        max_results=args.max_results,
        enable_deep_analysis=args.deep > 0,
        deep_analysis_count=args.deep,
        duration_filter=args.duration,
        output_file=Path(args.output) if args.output else None,
    )

    if args.json_output:
        print(report.to_json())
        return 0

    print(f"\n🎯 推荐结果: \"{report.query}\"")
    print(f"   搜索关键词: {report.search_keywords}")
    print(f"   候选视频: {report.total_candidates} → 推荐: {len(report.recommendations)} 个")
    print()

    for rec in report.recommendations:
        print(f"#{rec['rank']} [{rec['duration_display']}] {rec['title']}")
        print(f"   UP: {rec['author']}  |  播放: {rec['play_count']}  |  👍: {rec['like_count']}")
        print(f"   得分: {rec['score']:.2f}  |  字幕: {'✅' if rec['has_subtitle'] else '❌'}")
        print(f"   链接: {rec['url']}")
        if rec.get("why_recommend"):
            print(f"   理由: {', '.join(rec['why_recommend'])}")
        if rec.get("content_summary"):
            summary = rec["content_summary"]
            if isinstance(summary, dict) and summary.get("key_points"):
                print(f"   内容要点: {', '.join(summary['key_points'][:3])}")
        print()

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="bilibili-search",
        description="Bilibili 视频搜索与智能推荐",
    )

    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # --check
    parser.add_argument("--check", action="store_true", help="环境检查")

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

    # recommend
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
