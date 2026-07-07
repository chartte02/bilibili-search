"""字幕获取器 — 带 412 风控回退链。

借鉴 bilibili_learning_bot api/subtitles.py 的多路径 fallback 策略。
"""

from dataclasses import dataclass, field
from .wbi_sign import WbiSigner

PLAYER_WBI_URL = "https://api.bilibili.com/x/player/wbi/v2"
PLAYER_V2_URL = "https://api.bilibili.com/x/player/v2"


@dataclass
class SubtitleResult:
    """字幕获取结果。"""
    available: bool = False
    transcript_text: str | None = None
    languages: list[str] = field(default_factory=list)
    is_ai_subtitle: bool = False
    subtitle_urls: list[str] = field(default_factory=list)
    error: str | None = None


class SubtitleFetcher:
    """带 412 风控回退的字幕获取器。

    回退链：
    1. player/wbi/v2 (WBI 签名 + Cookie) → 检查 subtitle.subtitles
    2. 若 412 → player/v2 (无 WBI，无 Cookie)
    3. 检测 AI 字幕标记 (lan: ai-zh)
    """

    def __init__(self, signer: WbiSigner | None = None):
        self._signer = signer or WbiSigner()

    def fetch(
        self,
        aid: int,
        cid: int,
        bvid: str = "",
    ) -> SubtitleResult:
        """获取视频字幕，走 412 回退链。

        Args:
            aid: 视频 avid
            cid: 分 P 的 cid
            bvid: BV 号（仅用于日志）

        Returns:
            SubtitleResult
        """
        # 路径 1：WBI 签名请求
        try:
            data = self._signer.signed_request(PLAYER_WBI_URL, {
                "aid": aid,
                "cid": cid,
            })
            if data.get("code") == 0:
                return self._extract_subtitle_info(data)
            if data.get("code") == -412:
                # 风控 → 走 path 2
                pass
        except Exception:
            pass

        # 路径 2：无 WBI 回退
        try:
            data = self._signer.signed_request(PLAYER_V2_URL, {
                "aid": aid,
                "cid": cid,
            })
            if data.get("code") == 0:
                return self._extract_subtitle_info(data)
        except Exception:
            pass

        return SubtitleResult(available=False, error="所有字幕获取路径均失败")

    def _extract_subtitle_info(self, data: dict) -> SubtitleResult:
        """从 player API 响应中提取字幕信息。"""
        player_data = data.get("data", {})
        subtitle_data = player_data.get("subtitle", {})
        subtitles = subtitle_data.get("subtitles", [])

        if not subtitles:
            return SubtitleResult(available=False, error="无可用字幕")

        has_ai = any(
            s.get("lan_doc", "").startswith("AI")
            for s in subtitles
        )

        urls = [s.get("subtitle_url", "") for s in subtitles if s.get("subtitle_url")]
        # 清理 URL 协议前缀
        urls = ["https:" + u if u.startswith("//") else u for u in urls]

        return SubtitleResult(
            available=True,
            languages=[s.get("lan_doc", "未知") for s in subtitles],
            is_ai_subtitle=has_ai,
            subtitle_urls=urls,
        )

    def fetch_and_download(self, aid: int, cid: int, bvid: str = "") -> SubtitleResult:
        """获取字幕并下载文本内容。

        Args:
            aid: 视频 avid
            cid: 分 P 的 cid
            bvid: BV 号

        Returns:
            SubtitleResult（含 transcript_text）
        """
        result = self.fetch(aid, cid, bvid)
        if not result.available or not result.subtitle_urls:
            return result

        # 下载第一个可用的字幕 URL
        import json
        import urllib.request

        for url in result.subtitle_urls[:2]:
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36"
                        ),
                        "Referer": "https://www.bilibili.com/",
                    },
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    content = json.loads(raw)
                    # B 站字幕格式：{"body": [{"from": 0.0, "to": 1.0, "content": "..."}]}
                    body = content.get("body", [])
                    result.transcript_text = " ".join(
                        item.get("content", "") for item in body
                    )
                    break
            except Exception:
                continue

        return result
