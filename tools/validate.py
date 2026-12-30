"""Validate the public submission package (no model or network required)."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from taxonomy import ROLE_IDS, SKILL_IDS  # noqa: E402


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    errors: list[str] = []
    jobs = read_jsonl(ROOT / "data/clean/jobs.jsonl")
    if len(jobs) < 200:
        errors.append(f"Need >=200 jobs, found {len(jobs)}")
    if len(jobs) != len({r["doc_id"] for r in jobs}):
        errors.append("Duplicate doc_id in public dataset")
    if {r["track"] for r in jobs} - {"security", "network"}:
        errors.append("Unexpected track values")
    forbidden = {"job_id", "employer", "employer_internal", "url", "rec_id", "source_name"}
    if any(forbidden & set(r) for r in jobs):
        errors.append("Private/provenance field leaked into public dataset")
    for row in jobs:
        if len(row["description"]) < 60:
            errors.append(f"Short description: {row['doc_id']}")
        if row.get("source_platform") != "国家大学生就业服务平台（NCSS）":
            errors.append(f"Unexpected source: {row['doc_id']}")
    px_email = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
    px_phone = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
    px_url = re.compile(r"https?://|www\.")
    for row in jobs:
        text = row["title"] + " " + row["description"]
        if px_email.search(text) or px_phone.search(text) or px_url.search(text):
            errors.append(f"Potential PII remains in {row['doc_id']}")

    sample = read_jsonl(ROOT / "data/eval/sample.jsonl")
    gold = read_jsonl(ROOT / "data/eval/gold_annotations.jsonl")
    if len(sample) != 40:
        errors.append(f"Expected 40 sampled docs, found {len(sample)}")
    if len(gold) != len(sample):
        errors.append("Gold/sample count mismatch")
    gold_docs = {r["doc_id"] for r in gold}
    if {r["doc_id"] for r in sample} - gold_docs:
        errors.append("Gold labels missing for some sample docs")
    for row in gold:
        if not set(row.get("skills", [])) <= set(SKILL_IDS):
            errors.append(f"Unknown gold skill in {row['doc_id']}")
        if row.get("role") not in ROLE_IDS:
            errors.append(f"Unknown gold role in {row['doc_id']}")

    extractions = read_jsonl(ROOT / "data/extracted/extractions.jsonl")
    if len(extractions) != len(jobs):
        errors.append(f"Extraction count {len(extractions)} != jobs {len(jobs)}")
    for row in extractions:
        if not set(row.get("skills", [])) <= set(SKILL_IDS):
            errors.append(f"Unknown extracted skill in {row['doc_id']}")

    if not (ROOT / "data/eval/metrics.json").exists():
        errors.append("Missing metrics.json")
    else:
        metrics = json.loads((ROOT / "data/eval/metrics.json").read_text(encoding="utf-8"))
        for method in ("llm", "regex"):
            if method not in metrics.get("methods", {}):
                errors.append(f"Missing method in metrics: {method}")
        if len(metrics["methods"]["llm"]["per_label"]) != len(SKILL_IDS):
            errors.append("Per-label metric table does not cover the taxonomy")

    figures = list((ROOT / "reports/figures").glob("*.png"))
    if len(figures) < 6:
        errors.append(f"Expected at least 6 figures, found {len(figures)}")
    if not (ROOT / "README.md").exists():
        errors.append("Missing README.md")
    if not (ROOT / "reports/report.md").exists():
        errors.append("Missing reports/report.md")
    if not (ROOT / "reports/大模型时代网络安全岗位研究_分析报告.docx").exists():
        errors.append("Missing Word report")

    if errors:
        print("FAILED")
        for err in errors:
            print(" -", err)
        raise SystemExit(1)
    print(f"OK docs={len(jobs)} sample={len(sample)} gold={len(gold)} figures={len(figures)}")


if __name__ == "__main__":
    main()
