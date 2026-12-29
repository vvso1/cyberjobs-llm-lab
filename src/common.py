"""Shared paths, HTTP helpers and small utilities.

All network access used by this project is read-only, unauthenticated and
rate limited.  Raw pages and employer identifiers stay under data/private and
are excluded from the public repository.
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "private" / "raw"
PRIVATE = DATA / "private"
CLEAN = DATA / "clean"
EXTRACTED = DATA / "extracted"
EVAL = DATA / "eval"
QUALITY = DATA / "quality"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure_dirs() -> None:
    for p in (RAW, PRIVATE, CLEAN, EXTRACTED, EVAL, QUALITY):
        p.mkdir(parents=True, exist_ok=True)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_json(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def append_jsonl(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def stable_hash(value: str, n: int = 12) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:n]


def compact_ws(text: str) -> str:
    text = re.sub(r"[\u00a0\s]+", " ", text or "")
    return text.strip()


class PoliteSession:
    """A tiny retry/backoff client with an explicit minimum request interval."""

    def __init__(self, minimum_interval: float = 0.65):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": UA,
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Referer": "https://www.ncss.cn/student/jobs/index.html",
            }
        )
        self.minimum_interval = minimum_interval
        self.last_request = 0.0

    def _wait(self) -> None:
        elapsed = time.monotonic() - self.last_request
        if elapsed < self.minimum_interval:
            time.sleep(self.minimum_interval - elapsed)
        time.sleep(random.uniform(0.05, 0.15))
        self.last_request = time.monotonic()

    def get(self, url: str, *, attempts: int = 3, timeout: int = 40, **kwargs):
        last = None
        for attempt in range(1, attempts + 1):
            self._wait()
            try:
                response = self.session.get(url, timeout=timeout, **kwargs)
                if response.status_code == 200:
                    return response
                if response.status_code in {403, 429}:
                    time.sleep(5 * attempt)
                last = RuntimeError(f"HTTP {response.status_code}")
            except requests.RequestException as exc:  # network jitter is expected
                last = exc
                time.sleep(2 * attempt)
        raise RuntimeError(f"GET failed after {attempts} attempts: {url}") from last


def request_audit(kind: str, endpoint: str, status: int, size: int, *, job_id: str | None = None) -> None:
    """Write an audit line without exposing the original job identifier."""
    row = {
        "ts": now_iso(),
        "kind": kind,
        "endpoint": endpoint,
        "status": status,
        "bytes": size,
    }
    if job_id:
        row["job_id_sha256_12"] = stable_hash(job_id)
    append_jsonl(QUALITY / "request_audit.jsonl", row)
