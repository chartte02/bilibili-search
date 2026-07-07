"""与 bilibili-subtitle 技能的集成契约（Deprecated）。

新代码请使用 subtitles.py 中的 SubtitleFetcher 直接获取字幕。
本模块保留子进程调用方式，用于深度 AI 摘要场景。
"""

import json
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .errors import E501, BilibiliSearchError


@dataclass
class SubtitleResult:
    """bilibili-subtitle 调用结果。"""
    available: bool
    transcript_path: str | None = None
    summary_json_path: str | None = None
    summary_data: dict | None = None
    content_quality_score: float | None = None
    error: str | None = None


def _find_subtitle_skill_dir() -> Path | None:
    """查找 bilibili-subtitle 技能的安装目录。"""
    candidates = [
        Path.home() / ".agents" / "skills" / "bilibili-subtitle",
        Path.home() / ".claude" / "skills" / "bilibili-subtitle",
    ]
    for p in candidates:
        if p.exists():
            return p.resolve()
    return None


def invoke_subtitle_extraction(
    bvid: str,
    output_dir: Path | None = None,
    skip_proofread: bool = True,
    timeout: int = 120,
) -> SubtitleResult:
    """调用 bilibili-subtitle 提取字幕并生成摘要。

    Args:
        bvid: 视频 BV 号
        output_dir: 输出目录（默认 /tmp/bilibili-search/{bvid}/）
        skip_proofread: 跳过 AI 校对以加速
        timeout: 超时秒数

    Returns:
        SubtitleResult 包含转录/摘要结果
    """
    skill_dir = _find_subtitle_skill_dir()
    if skill_dir is None:
        return SubtitleResult(available=False, error="bilibili-subtitle 未安装")

    if output_dir is None:
        output_dir = Path(tempfile.gettempdir()) / "bilibili-search" / bvid
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        "pixi", "run", "python", "-m", "bilibili_subtitle",
        bvid,
        "-o", str(output_dir),
        "--json-output",
    ]
    if skip_proofread:
        cmd.append("--skip-proofread")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(skill_dir),
        )
    except FileNotFoundError:
        return SubtitleResult(
            available=False,
            error="pixi 命令不可用，请确保已安装 pixi",
        )
    except subprocess.TimeoutExpired:
        return SubtitleResult(
            available=False,
            error=f"字幕提取超时（>{timeout}秒）",
        )

    # 解析输出
    if result.returncode not in (0, 3):
        return SubtitleResult(
            available=False,
            error=f"bilibili-subtitle 返回错误码 {result.returncode}: {result.stderr[:200]}",
        )

    # 尝试解析 JSON 输出
    summary_data = None
    try:
        summary_data = json.loads(result.stdout)
    except json.JSONDecodeError:
        pass

    # 查找输出文件
    transcript_path = None
    summary_json_path = None

    for f in output_dir.rglob("*"):
        if f.suffix == ".srt" or f.suffix == ".vtt":
            transcript_path = str(f)
        if f.name.endswith("summary.json"):
            summary_json_path = str(f)

    # 计算内容质量分数
    quality_score = None
    if summary_data:
        score = 0.5  # 基础分（有内容）
        # 有结构化摘要 -> 加分
        if summary_data.get("key_points"):
            score += 0.2
        if summary_data.get("outline"):
            score += 0.15
        if summary_data.get("entities"):
            score += 0.15
        quality_score = min(score, 1.0)

    return SubtitleResult(
        available=transcript_path is not None or summary_data is not None,
        transcript_path=transcript_path,
        summary_json_path=summary_json_path,
        summary_data=summary_data,
        content_quality_score=quality_score,
    )


def invoke_subtitle_batch(
    bvids: list[str],
    output_dir: str | None = None,
    max_parallel: int = 3,
) -> dict[str, SubtitleResult]:
    """批量调用 bilibili-subtitle（顺序执行，避免 API 限流）。

    Args:
        bvids: BV 号列表
        output_dir: 输出根目录
        max_parallel: 保留参数，当前为顺序执行

    Returns:
        bvid -> SubtitleResult 的映射
    """
    results = {}
    for bvid in bvids:
        od = None
        if output_dir:
            od = Path(output_dir) / bvid
        results[bvid] = invoke_subtitle_extraction(bvid, output_dir=od)
        # 避免请求过于密集
        time.sleep(1)
    return results
