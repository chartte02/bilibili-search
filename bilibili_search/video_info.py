"""Bilibili 视频信息 API 客户端。

获取视频详情、统计数据、字幕可用性检测。
"""

from dataclasses import dataclass, field
from .wbi_sign import WbiSigner
from .errors import E301, BilibiliSearchError

VIEW_URL = "https://api.bilibili.com/x/web-interface/view"
PLAYER_URL = "https://api.bilibili.com/x/player/wbi/v2"


@dataclass
class VideoPage:
    """视频分 P 信息。"""
    cid: int
    title: str = ""
    duration_seconds: int = 0
    page: int = 1


@dataclass
class SubtitleAvailability:
    """字幕可用性信息。"""
    has_subtitle: bool = False
    has_ai_subtitle: bool = False
    languages: list[str] = field(default_factory=list)


@dataclass
class VideoDetail:
    """视频完整详情。"""
    bvid: str
    avid: int = 0
    cid: int = 0
    title: str = ""
    description: str = ""
    author: str = ""
    mid: int = 0             # 作者 UID
    duration_seconds: int = 0
    play_count: int = 0
    like_count: int = 0
    coin_count: int = 0
    favorite_count: int = 0
    comment_count: int = 0
    share_count: int = 0
    pubdate: int = 0
    tags: list[str] = field(default_factory=list)
    pages: list[VideoPage] = field(default_factory=list)
    subtitle: SubtitleAvailability = field(default_factory=SubtitleAvailability)
    subtitle_text: str | None = None   # 缓存字幕文本内容


class VideoInfoClient:
    """Bilibili 视频信息客户端。"""

    def __init__(self, signer: WbiSigner | None = None):
        self._signer = signer or WbiSigner()

    def get_video_info(self, bvid: str) -> VideoDetail:
        """获取视频详细信息。

        Args:
            bvid: 视频 BV 号

        Returns:
            VideoDetail 完整视频信息
        """
        data = self._signer.signed_request(VIEW_URL, {"bvid": bvid})

        if data.get("code") == -404:
            raise BilibiliSearchError(E301, f"视频 {bvid} 不可用")

        info = data.get("data", {}) if data.get("code") == 0 else {}
        if not info:
            raise BilibiliSearchError(E301, f"视频 {bvid} 不存在")

        stat = info.get("stat", {})
        owner = info.get("owner", {})

        # 解析分 P 信息
        pages = []
        cid = info.get("cid", 0)
        for p in info.get("pages", []):
            pages.append(VideoPage(
                cid=p.get("cid", 0),
                title=p.get("part", ""),
                duration_seconds=p.get("duration", 0),
                page=p.get("page", 1),
            ))
            if not cid and p.get("page", 1) == 1:
                cid = p.get("cid", 0)

        detail = VideoDetail(
            bvid=bvid,
            avid=info.get("aid", 0),
            cid=cid,
            title=info.get("title", ""),
            description=info.get("desc", ""),
            author=owner.get("name", ""),
            mid=owner.get("mid", 0),
            duration_seconds=info.get("duration", 0),
            play_count=stat.get("view", 0),
            like_count=stat.get("like", 0),
            coin_count=stat.get("coin", 0),
            favorite_count=stat.get("favorite", 0),
            comment_count=stat.get("reply", 0),
            share_count=stat.get("share", 0),
            pubdate=info.get("pubdate", 0),
            tags=_parse_tags(info.get("tname", "")),
            pages=pages,
        )

        # 获取字幕可用性
        if cid:
            detail.subtitle = self._get_subtitle_info(str(detail.avid), cid)

        return detail

    def batch_get_info(self, bvids: list[str]) -> list[VideoDetail]:
        """批量获取视频详情。

        Args:
            bvids: BV 号列表

        Returns:
            VideoDetail 列表（跳过不可用的视频）
        """
        results = []
        for bvid in bvids:
            try:
                results.append(self.get_video_info(bvid))
            except BilibiliSearchError:
                continue
        return results

    def fetch_subtitle_text(self, bvid: str, aid: int, cid: int) -> str | None:
        """获取视频字幕文本（使用 SubtitleFetcher，支持 412 回退）。

        Args:
            bvid: BV 号
            aid: 视频 avid
            cid: 分 P cid

        Returns:
            字幕纯文本，无字幕返回 None
        """
        try:
            from .subtitles import SubtitleFetcher
            fetcher = SubtitleFetcher(self._signer)
            result = fetcher.fetch_and_download(aid, cid, bvid)
            return result.transcript_text if result.available else None
        except Exception:
            return None

    def _get_subtitle_info(self, aid: str, cid: int) -> SubtitleAvailability:
        """通过 Player API 检测字幕可用性。"""
        try:
            data = self._signer.signed_request(PLAYER_URL, {
                "aid": aid,
                "cid": cid,
            })
        except BilibiliSearchError:
            return SubtitleAvailability()

        if data.get("code") != 0:
            return SubtitleAvailability()

        subtitles = data.get("data", {}).get("subtitle", {}).get("subtitles", [])
        if not subtitles:
            return SubtitleAvailability()

        has_ai = any(
            s.get("lan_doc", "").startswith("AI")
            for s in subtitles
        )

        return SubtitleAvailability(
            has_subtitle=True,
            has_ai_subtitle=has_ai,
            languages=[s.get("lan_doc", "未知") for s in subtitles],
        )


def _parse_tags(tname: str) -> list[str]:
    """解析 B 站标签字符串（逗号分隔）。"""
    if not tname:
        return []
    return [t.strip() for t in tname.split(",") if t.strip()]
