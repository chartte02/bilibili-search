"""CLI 冒烟测试。"""

import sys
import pytest
from bilibili_search.__main__ import main


def test_help_output():
    """验证 CLI 帮助不崩溃。"""
    sys.argv = ["bilibili_search", "--help"]
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 0
