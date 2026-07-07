"""基于文件的简单缓存，用于 WBI 密钥等需要持久化的数据。"""

import json
import time
from pathlib import Path


class FileCache:
    """文件缓存，支持 TTL 过期自动刷新。"""

    def __init__(self, cache_dir: Path | None = None):
        if cache_dir is None:
            cache_dir = Path.home() / ".cache" / "bilibili-search"
        self._dir = cache_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._file = self._dir / "cache.json"

    def _read(self) -> dict:
        if not self._file.exists():
            return {}
        try:
            return json.loads(self._file.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _write(self, data: dict) -> None:
        self._file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get(self, key: str, ttl_seconds: int = 86400) -> str | None:
        """获取缓存值，过期返回 None。"""
        data = self._read()
        entry = data.get(key)
        if entry is None:
            return None
        if time.time() - entry.get("ts", 0) > ttl_seconds:
            return None
        return entry.get("value")

    def set(self, key: str, value: str) -> None:
        """写入缓存值。"""
        data = self._read()
        data[key] = {"value": value, "ts": int(time.time())}
        self._write(data)

    def get_json(self, key: str, ttl_seconds: int = 86400) -> dict | list | None:
        """获取 JSON 可序列化的缓存值，支持 dict/list 等复杂类型。"""
        data = self._read()
        entry = data.get(key)
        if entry is None:
            return None
        if time.time() - entry.get("ts", 0) > ttl_seconds:
            return None
        return entry.get("value")

    def set_json(self, key: str, value: dict | list) -> None:
        """写入 JSON 可序列化的缓存值（支持 dict/list 等复杂类型）。"""
        data = self._read()
        data[key] = {"value": value, "ts": int(time.time())}
        self._write(data)

    def clear(self) -> None:
        """清空所有缓存。"""
        if self._file.exists():
            self._file.unlink()
