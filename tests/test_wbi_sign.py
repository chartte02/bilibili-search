"""WBI 签名模块测试。"""

import pytest
from bilibili_search.wbi_sign import _extract_key_from_url, MIXIN_KEY_ENC_TAB
from bilibili_search.errors import BilibiliSearchError


def test_extract_key_from_url_png():
    url = "https://i0.hdslb.com/bfs/wbi/7cd084941338484a.png"
    assert _extract_key_from_url(url) == "7cd084941338484a"


def test_extract_key_from_url_jpg():
    url = "https://i0.hdslb.com/bfs/wbi/abc123def456.jpg"
    assert _extract_key_from_url(url) == "abc123def456"


def test_extract_key_from_invalid_url():
    with pytest.raises(BilibiliSearchError):
        _extract_key_from_url("https://example.com/other/url.png")


def test_mixin_key_table_has_64_indices():
    assert len(MIXIN_KEY_ENC_TAB) == 64
    assert sorted(MIXIN_KEY_ENC_TAB) == list(range(64))


def test_mixin_key_computation():
    """验证 WBI mixin_key 计算逻辑。"""
    img_key = "7cd084941338484a"
    sub_key = "abc123def456"
    raw = img_key + sub_key

    result = "".join(
        raw[i] for i in MIXIN_KEY_ENC_TAB if i < len(raw)
    )[:32]

    # 手动验证几个位置
    assert result[0] == raw[46 % len(raw)]
    assert len(result) == 32
