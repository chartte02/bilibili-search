"""Bilibili 搜索 API 客户端。"""

from dataclasses import dataclass, field
from .wbi_sign import WbiSigner
from .errors import E201, E202, BilibiliSearchError

SEARCH_URL = "https://api.bilibili.com/x/web-interface/wbi/search/type"


@dataclass
class VideoCard:
    """搜索结果中的视频摘要信息。"""
    bvid: str
    aid: int
    title: str
    author: str
    mid: int = 0            # UP 主 UID
    play_count: int = 0
    danmaku_count: int = 0
    duration: str = ""       # "mm:ss" 或 "hh:mm:ss"
    pubdate: int = 0         # Unix 时间戳
    description: str = ""
    pic_url: str = ""
    tag: str = ""            # 逗号分隔的标签


@dataclass
class SearchResult:
    """单次搜索的结果。"""
    keyword: str
    total_results: int
    page: int
    videos: list[VideoCard] = field(default_factory=list)


class SearchClient:
    """Bilibili 视频搜索客户端。"""

    def __init__(self, signer: WbiSigner | None = None):
        self._signer = signer or WbiSigner()

    def search(
        self,
        keyword: str,
        page: int = 1,
        order: str = "totalrank",
        duration: int = 0,
        tids: int = 0,
    ) -> SearchResult:
        """在 B 站搜索视频。

        Args:
            keyword: 搜索关键词
            page: 页码 (1-50)
            order: 排序方式 (totalrank/click/pubdate/dm/stow)
            duration: 时长筛选 (0=全部, 1=<10分钟, 2=10-30分钟, 3=30-60分钟, 4=>60分钟)
            tids: 分区 ID (0=全部)

        Returns:
            SearchResult 包含视频列表
        """
        params = {
            "search_type": "video",
            "keyword": keyword,
            "page": page,
            "order": order,
            "duration": duration,
            "tids": tids,
        }

        data = self._signer.signed_request(SEARCH_URL, params)

        if data.get("code") == -412:
            raise BilibiliSearchError(E202, f"搜索 '{keyword}' 被限流")

        result_data = data.get("data", {}) if data.get("code") == 0 else {}
        total = result_data.get("numResults", 0)
        raw_videos = result_data.get("result", [])

        videos = []
        for item in raw_videos:
            videos.append(VideoCard(
                bvid=item.get("bvid", ""),
                aid=item.get("aid", 0),
                title=_clean_html(item.get("title", "")),
                author=item.get("author", ""),
                mid=item.get("mid", 0),
                play_count=item.get("play", 0),
                danmaku_count=item.get("video_review", 0),
                duration=item.get("duration", "00:00"),
                pubdate=item.get("pubdate", 0),
                description=_clean_html(item.get("description", "")),
                pic_url=item.get("pic", ""),
                tag=item.get("tag", ""),
            ))

        return SearchResult(
            keyword=keyword,
            total_results=total,
            page=page,
            videos=videos,
        )

    def search_multi(
        self,
        keywords: list[str],
        page: int = 1,
        order: str = "totalrank",
        duration: int = 0,
        tids: int = 0,
    ) -> list[SearchResult]:
        """使用多组关键词并行搜索。

        Args:
            keywords: 关键词列表
            page: 每组的页码
            order: 排序方式
            duration: 时长筛选
            tids: 分区 ID

        Returns:
            每个关键词对应的 SearchResult 列表
        """
        results = []
        for kw in keywords:
            try:
                result = self.search(
                    keyword=kw,
                    page=page,
                    order=order,
                    duration=duration,
                    tids=tids,
                )
                results.append(result)
            except BilibiliSearchError as e:
                if e.error_info.code == "E201":
                    results.append(SearchResult(
                        keyword=kw, total_results=0, page=page
                    ))
                else:
                    raise
        return results


def _clean_html(text: str) -> str:
    """去除 HTML 标签（B 站返回的标题/描述可能含 <em> 等标签）。"""
    import re
    return re.sub(r"<[^>]+>", "", text)
