"""Create the stratified annotation sample (before looking at model output)."""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import CLEAN, EVAL, ensure_dirs, now_iso, read_jsonl, write_json, write_jsonl  # noqa: E402

SAMPLE_SIZE = 40
SECURITY_N = 30
NETWORK_N = 10
SEED = 20261227


def main() -> None:
    ensure_dirs()
    jobs = read_jsonl(CLEAN / "jobs.jsonl")
    if not jobs:
        raise SystemExit("No clean jobs; run build_dataset.py first")
    rng = random.Random(SEED)
    security = [j for j in jobs if j["track"] == "security"]
    network = [j for j in jobs if j["track"] == "network"]
    rng.shuffle(security)
    rng.shuffle(network)
    chosen = security[:SECURITY_N] + network[:NETWORK_N]
    if len(chosen) < SAMPLE_SIZE:
        # If one stratum is short, top up from the other track and record it.
        used = {j["doc_id"] for j in chosen}
        rest = [j for j in jobs if j["doc_id"] not in used]
        rng.shuffle(rest)
        chosen += rest[: SAMPLE_SIZE - len(chosen)]
    chosen.sort(key=lambda j: j["doc_id"])
    rows = [
        {
            "doc_id": j["doc_id"],
            "title": j["title"],
            "description": j["description"],
            "track": j["track"],
            "province": j["province"],
            "degree": j["degree"],
            "salary_text": j["salary_text"],
            "publish_date": j["publish_date"],
            "is_internship": j["is_internship"],
        }
        for j in chosen
    ]
    write_jsonl(EVAL / "sample.jsonl", rows)
    write_json(
        EVAL / "sample_method.json",
        {
            "generated_at": now_iso(),
            "seed": SEED,
            "method": "stratified simple random sample by track",
            "population": len(jobs),
            "population_track_counts": dict(Counter(j["track"] for j in jobs)),
            "target": {"security": SECURITY_N, "network": NETWORK_N, "total": SAMPLE_SIZE},
            "actual": dict(Counter(j["track"] for j in rows)),
            "sort": "doc_id",
            "sampling_note": "Sample is drawn with Python random.Random(seed); no model output was consulted.",
        },
    )

    lines = ["# 标注文档清单", ""]
    for row in rows:
        lines += [
            f"## {row['doc_id']}　{row['title']}",
            f"- 轨道：{row['track']}　地区：{row['province']}　学历：{row['degree']}",
            "",
            row["description"],
            "",
        ]
    (EVAL / "annotation_packet.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"sample={len(rows)} tracks={dict(Counter(r['track'] for r in rows))}")


if __name__ == "__main__":
    main()
