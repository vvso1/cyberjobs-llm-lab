"""Fetch and parse the public detail page for each candidate job.

The raw HTML is cached under data/private/raw/details and is not published.
Only job_id hashes are written to the public request-audit log.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from lxml import html

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    PRIVATE,
    RAW,
    PoliteSession,
    compact_ws,
    ensure_dirs,
    now_iso,
    read_jsonl,
    request_audit,
    write_json,
    write_jsonl,
)

DETAIL_DIR = RAW / "details"
DETAIL_URL = "https://www.ncss.cn/student/jobs/{job_id}/detail.html"


def parse_detail(raw: bytes) -> dict:
    doc = html.fromstring(raw.decode("utf-8", "replace"))
    title_nodes = doc.xpath('//*[@id="jobName"]')
    title = compact_ws(title_nodes[0].text_content()) if title_nodes else ""
    boxes = doc.xpath('//div[contains(@class,"jobdetail-box")]')
    description = ""
    if boxes:
        # Drop form controls and scripts if a future template nests them.
        for bad in boxes[0].xpath(".//script|.//style"):
            bad.getparent().remove(bad)
        description = compact_ws(boxes[0].text_content())
    salary_nodes = doc.xpath('//ul[contains(@class,"salary")]')
    salary_text = compact_ws(salary_nodes[0].text_content()) if salary_nodes else ""
    source_nodes = doc.xpath('//div[contains(@class,"source-rl")]')
    source = compact_ws(source_nodes[0].text_content()) if source_nodes else ""
    # Some NCSS records only repeat the title in jobdetail-box.  They are not
    # usable for information extraction and must be counted as missing.
    ok = bool(description) and len(description) >= 40 and description != title
    return {
        "detail_title": title,
        "detail_description": description,
        "salary_text": salary_text,
        "detail_source": source,
        "detail_ok": ok,
        "detail_bytes": len(raw),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="use only the first N candidates (0 = all)")
    args = parser.parse_args()
    ensure_dirs()
    DETAIL_DIR.mkdir(parents=True, exist_ok=True)
    candidates = read_jsonl(PRIVATE / "candidates.jsonl")
    if args.limit:
        candidates = candidates[: args.limit]
    if not candidates:
        raise SystemExit("No candidates. Run collect_search.py first.")
    client = PoliteSession(minimum_interval=0.7)
    out = []
    started = now_iso()
    fetched = cached = failed = ok_count = 0

    for idx, cand in enumerate(candidates, 1):
        job_id = cand["job_id"]
        path = DETAIL_DIR / f"{job_id}.html"
        raw: bytes | None = None
        if path.exists() and path.stat().st_size > 500:
            raw = path.read_bytes()
            cached += 1
        else:
            try:
                response = client.get(DETAIL_URL.format(job_id=job_id), timeout=45)
                raw = response.content
                path.write_bytes(raw)
                request_audit("detail", "student/jobs/{job_id}/detail.html", response.status_code, len(raw), job_id=job_id)
                fetched += 1
            except Exception as exc:
                failed += 1
                print(f"DETAIL_ERROR {idx}/{len(candidates)}: {exc}", flush=True)
                time.sleep(1.0)
        row = dict(cand)
        if raw is not None:
            try:
                row.update(parse_detail(raw))
            except Exception as exc:
                row.update({"detail_ok": False, "parse_error": str(exc)[:200]})
        else:
            row.update({"detail_ok": False, "parse_error": "no_raw_file"})
        if row.get("detail_ok"):
            ok_count += 1
        elif row.get("detail_description"):
            row["detail_note"] = "short_or_title_only"
        else:
            row["detail_note"] = "empty"
        out.append(row)
        if idx % 25 == 0 or idx == len(candidates):
            print(
                f"detail {idx}/{len(candidates)} ok={ok_count} fetched={fetched} cached={cached} failed={failed}",
                flush=True,
            )

    write_jsonl(PRIVATE / "details_parsed.jsonl", out)
    summary = {
        "started_at": started,
        "finished_at": now_iso(),
        "candidates": len(candidates),
        "fetched": fetched,
        "cached": cached,
        "failed_requests": failed,
        "detail_ok": ok_count,
        "detail_missing": len(candidates) - ok_count,
        "minimum_interval_seconds": 0.7,
    }
    write_json(PRIVATE / "detail_fetch_summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
