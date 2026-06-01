"""Bilibili WBI v2 签名算法实现。

参考：https://github.com/SocialSisterYi/bilibili-API-collect
"""

import hashlib
import json
import re
import time
import urllib.request
import urllib.parse
from pathlib import Path

from .cache import FileCache
from .errors import E101, E102, E103, BilibiliSearchError

# 固定的字符重排索引表（来自 bilibili 前端代码）
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 10


def _http_get(url: str, headers: dict | None = None) -> dict:
    """发起 HTTP GET 请求并返回解析后的 JSON。"""
    if headers is None:
        headers = {}
    headers.setdefault("User-Agent", USER_AGENT)
    headers.setdefault("Referer", "https://www.bilibili.com/")

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise BilibiliSearchError(E101, str(e))
    except json.JSONDecodeError as e:
        raise BilibiliSearchError(E101, f"JSON 解析失败: {e}")


def _extract_key_from_url(url: str) -> str:
    """从 wbi_img URL 中提取 key 部分。

    例如：https://i0.hdslb.com/bfs/wbi/7cd084941338484a.png
    提取出：7cd084941338484a
    """
    match = re.search(r"/wbi/([a-f0-9]+)\.(?:png|jpg)", url)
    if not match:
        raise BilibiliSearchError(E103, f"无法从 URL 提取 key: {url}")
    return match.group(1)


class WbiSigner:
    """WBI v2 签名器，自动管理密钥获取和缓存。"""

    def __init__(self, cache_dir: str | None = None):
        self._cache = FileCache(
            Path(cache_dir) if cache_dir else None
        )

    def _fetch_mixin_key(self) -> str:
        """获取或计算 mixin_key（24 小时缓存）。

        从 nav 接口获取 img_key 和 sub_key，
        拼接后通过 MIXIN_KEY_ENC_TAB 重排取前 32 位。
        """
        cached = self._cache.get("mixin_key", ttl_seconds=86400)
        if cached:
            return cached

        data = _http_get(NAV_URL)

        if data.get("code") == -412:
            raise BilibiliSearchError(E102)

        wbi_img = data.get("data", {}).get("wbi_img")
        if not wbi_img:
            raise BilibiliSearchError(E103, "nav 接口未返回 wbi_img 字段")

        img_key = _extract_key_from_url(wbi_img.get("img_url", ""))
        sub_key = _extract_key_from_url(wbi_img.get("sub_url", ""))

        raw = img_key + sub_key

        mixin_key = "".join(
            raw[i] for i in MIXIN_KEY_ENC_TAB if i < len(raw)
        )[:32]

        self._cache.set("mixin_key", mixin_key)
        return mixin_key

    def sign(self, params: dict) -> dict:
        """为请求参数添加 w_rid 和 wts 签名。

        Args:
            params: 原始请求参数字典（不包含 w_rid 和 wts）

        Returns:
            添加了 w_rid 和 wts 的新参数字典
        """
        mixin_key = self._fetch_mixin_key()

        params = params.copy()
        params["wts"] = int(time.time())

        # 按键排序
        sorted_params = sorted(params.items())

        # 过滤特殊字符 !'()* 并 URL 编码
        encoded = urllib.parse.urlencode(sorted_params)

        # MD5(encoded + mixin_key)
        w_rid = hashlib.md5(
            (encoded + mixin_key).encode("utf-8")
        ).hexdigest()

        params["w_rid"] = w_rid
        return params

    def signed_request(
        self, url: str, params: dict | None = None
    ) -> dict:
        """发起带 WBI 签名的 GET 请求。

        Args:
            url: API 端点 URL
            params: 查询参数（不含 w_rid/wts）

        Returns:
            解析后的 JSON 响应
        """
        if params is None:
            params = {}

        signed_params = self.sign(params)
        query = urllib.parse.urlencode(signed_params)
        full_url = f"{url}?{query}"

        # 添加必要 Cookie（buvid3 非必须但推荐）
        headers = {
            "Cookie": "buvid3=auto-generated",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

        data = _http_get(full_url, headers=headers)

        # 如果返回 -412 说明签名过期，刷新 key 后重试一次
        if data.get("code") == -412:
            self._cache.clear()
            signed_params = self.sign(params)
            query = urllib.parse.urlencode(signed_params)
            full_url = f"{url}?{query}"
            data = _http_get(full_url, headers=headers)

        return data
