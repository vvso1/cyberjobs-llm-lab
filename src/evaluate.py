"""Evaluate LLM extraction and the regex baseline against the human-labelled set."""
from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import EVAL, EXTRACTED, QUALITY, ROOT, ensure_dirs, now_iso, read_jsonl, write_json, write_jsonl  # noqa: E402
from taxonomy import (  # noqa: E402
    ROLE_IDS,
    ROLE_LABEL,
    SKILL_IDS,
    SKILL_LABEL,
    regex_extract,
    regex_role,
)

SEED = 20261227
BOOTSTRAPS = 2000


def set_metrics(gold: list[set[str]], pred: list[set[str]], labels: list[str]) -> dict:
    tp = fp = fn = 0
    per_label = {}
    for label in labels:
        ltp = sum(1 for g, p in zip(gold, pred) if label in g and label in p)
        lfp = sum(1 for g, p in zip(gold, pred) if label not in g and label in p)
        lfn = sum(1 for g, p in zip(gold, pred) if label in g and label not in p)
        tp += ltp
        fp += lfp
        fn += lfn
        precision = ltp / (ltp + lfp) if ltp + lfp else 0.0
        recall = ltp / (ltp + lfn) if ltp + lfn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {
            "support": ltp + lfn,
            "predicted": ltp + lfp,
            "tp": ltp,
            "fp": lfp,
            "fn": lfn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    supported = [v["f1"] for v in per_label.values() if v["support"] > 0]
    macro_f1 = float(np.mean(supported)) if supported else 0.0
    supported_precision = [v["precision"] for v in per_label.values() if v["support"] > 0]
    supported_recall = [v["recall"] for v in per_label.values() if v["support"] > 0]
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "micro_precision": precision,
        "micro_recall": recall,
        "micro_f1": f1,
        "macro_f1": macro_f1,
        "macro_precision": float(np.mean(supported_precision)) if supported_precision else 0.0,
        "macro_recall": float(np.mean(supported_recall)) if supported_recall else 0.0,
        "supported_labels": len(supported),
        "per_label": per_label,
    }


def bootstrap_doc_metric(gold: list[set[str]], pred: list[set[str]], labels: list[str], seed: int = SEED):
    rng = random.Random(seed)
    n = len(gold)
    values = []
    for _ in range(BOOTSTRAPS):
        idx = [rng.randrange(n) for _ in range(n)]
        g = [gold[i] for i in idx]
        p = [pred[i] for i in idx]
        # compute micro F1 on this replicate without per-label overhead
        tp = sum(len(gi & pi) for gi, pi in zip(g, p))
        fp = sum(len(pi - gi) for gi, pi in zip(g, p))
        fn = sum(len(gi - pi) for gi, pi in zip(g, p))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        values.append(f1)
    return sorted(values)


def percentile_ci(values: list[float], alpha: float = 0.05) -> list[float]:
    if not values:
        return [0.0, 0.0]
    lo = values[int((alpha / 2) * len(values))]
    hi = values[min(len(values) - 1, int((1 - alpha / 2) * len(values)) - 1)]
    return [round(lo, 4), round(hi, 4)]


def micro_f1(gold: list[set[str]], pred: list[set[str]]) -> float:
    tp = sum(len(g & p) for g, p in zip(gold, pred))
    fp = sum(len(p - g) for g, p in zip(gold, pred))
    fn = sum(len(g - p) for g, p in zip(gold, pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def paired_f1_diff(gold: list[set[str]], pred_a: list[set[str]], pred_b: list[set[str]]):
    rng = random.Random(SEED)
    n = len(gold)
    values = []
    for _ in range(BOOTSTRAPS):
        idx = [rng.randrange(n) for _ in range(n)]
        g = [gold[i] for i in idx]
        a = [pred_a[i] for i in idx]
        b = [pred_b[i] for i in idx]
        values.append(micro_f1(g, a) - micro_f1(g, b))
    values.sort()
    return values


def main() -> None:
    ensure_dirs()
    sample = read_jsonl(EVAL / "sample.jsonl")
    gold_rows = read_jsonl(EVAL / "gold_annotations.jsonl")
    if not gold_rows:
        raise SystemExit("No gold_annotations.jsonl")
    gold_map = {r["doc_id"]: r for r in gold_rows}
    missing = [r["doc_id"] for r in sample if r["doc_id"] not in gold_map]
    if missing:
        raise SystemExit(f"Gold labels missing for sample docs: {missing[:10]}")
    jobs_map = {r["doc_id"]: r for r in sample}
    llm_map = {r["doc_id"]: r for r in read_jsonl(EXTRACTED / "extractions.jsonl")}
    if any(r["doc_id"] not in llm_map for r in sample):
        raise SystemExit("LLM extractions missing for sample docs")

    # Optional primary output (first attempt) for a recovery-sensitivity check.
    primary_map: dict[str, set[str]] = {}
    for rec in read_jsonl(EXTRACTED / "raw_responses.jsonl"):
        if rec.get("doc_id") not in gold_map:
            continue
        attempts = rec.get("attempts") or []
        first = attempts[0] if attempts else {}
        if first.get("parse") == "ok" and isinstance(first.get("normalised"), dict):
            primary_map[rec["doc_id"]] = set(first["normalised"].get("skills") or [])
        else:
            primary_map[rec["doc_id"]] = set()

    docs = sorted(sample, key=lambda r: r["doc_id"])
    gold_sets = [set(gold_map[r["doc_id"]].get("skills") or []) for r in docs]
    llm_sets = [set(llm_map[r["doc_id"]].get("skills") or []) for r in docs]
    regex_sets = [set(regex_extract(jobs_map[r["doc_id"]]["title"] + "\n" + jobs_map[r["doc_id"]]["description"])) for r in docs]
    primary_sets = [primary_map.get(r["doc_id"], set()) for r in docs]
    union_sets = [a | b for a, b in zip(llm_sets, regex_sets)]
    inter_sets = [a & b for a, b in zip(llm_sets, regex_sets)]

    methods = {
        "llm": llm_sets,
        "regex": regex_sets,
        "llm_primary_before_empty_recovery": primary_sets,
        "hybrid_union": union_sets,
        "hybrid_intersection": inter_sets,
    }
    small_path = EXTRACTED / "extractions_1.5b_sample.jsonl"
    small_map = {}
    if small_path.exists():
        small_map = {r["doc_id"]: r for r in read_jsonl(small_path)}
        if all(r["doc_id"] in small_map for r in docs):
            methods["llm_1_5b"] = [set(small_map[r["doc_id"]].get("skills") or []) for r in docs]
    metrics = {name: set_metrics(gold_sets, preds, SKILL_IDS) for name, preds in methods.items()}
    # 95% paired bootstrap CIs for micro-F1 and the difference vs regex.
    ci = {}
    for name, preds in methods.items():
        vals = bootstrap_doc_metric(gold_sets, preds, SKILL_IDS)
        ci[name] = percentile_ci(vals)
    ci["llm_minus_regex"] = percentile_ci(paired_f1_diff(gold_sets, llm_sets, regex_sets))

    role_metrics = {}
    gold_roles = [gold_map[r["doc_id"]].get("role") or "R13" for r in docs]
    role_predictions = {
        "llm": [llm_map[r["doc_id"]].get("role") or "R13" for r in docs],
        "regex": [regex_role(jobs_map[r["doc_id"]]["title"] + "\n" + jobs_map[r["doc_id"]]["description"]) for r in docs],
    }
    if "llm_1_5b" in methods:
        role_predictions["llm_1_5b"] = [small_map[r["doc_id"]].get("role") or "R13" for r in docs]
    for name, roles in role_predictions.items():
        accuracy = sum(a == b for a, b in zip(gold_roles, roles)) / len(gold_roles)
        confusion = Counter(zip(gold_roles, roles))
        role_metrics[name] = {
            "accuracy": accuracy,
            "labels_correct": sum(a == b for a, b in zip(gold_roles, roles)),
            "labels_total": len(gold_roles),
            "confusion": {f"{g}->{p}": n for (g, p), n in sorted(confusion.items())},
        }

    # AI-related agreement, if the annotator filled the field.
    ai_gold = [gold_map[r["doc_id"]].get("ai_related") for r in docs]
    ai_pred = [bool(llm_map[r["doc_id"]].get("ai_related")) for r in docs]
    ai_eval = {}
    if all(v is not None for v in ai_gold):
        tp = sum(g is True and p for g, p in zip(ai_gold, ai_pred))
        fp = sum(g is not True and p for g, p in zip(ai_gold, ai_pred))
        fn = sum(g is True and not p for g, p in zip(ai_gold, ai_pred))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        ai_eval = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": precision,
            "recall": recall,
            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "accuracy": sum(g is p for g, p in zip(ai_gold, ai_pred)) / len(docs),
        }

    # Per-document results.
    per_doc = []
    for r, g, l, x in zip(docs, gold_sets, llm_sets, regex_sets):
        per_doc.append(
            {
                "doc_id": r["doc_id"],
                "title": r["title"],
                "track": r["track"],
                "gold_n": len(g),
                "llm_n": len(l),
                "regex_n": len(x),
                "llm_tp": len(g & l),
                "llm_fp": len(l - g),
                "llm_fn": len(g - l),
                "regex_tp": len(g & x),
                "regex_fp": len(x - g),
                "regex_fn": len(g - x),
                "llm_extra": sorted(l - g),
                "llm_missed": sorted(g - l),
            }
        )
    write_jsonl(EVAL / "per_document.jsonl", per_doc)
    write_jsonl(EVAL / "predictions_llm.jsonl", [
        {"doc_id": r["doc_id"], "skills": sorted(llm_map[r["doc_id"]].get("skills") or []), "role": llm_map[r["doc_id"]].get("role")} for r in docs
    ])
    write_jsonl(EVAL / "predictions_regex.jsonl", [
        {"doc_id": r["doc_id"], "skills": sorted(regex_extract(jobs_map[r["doc_id"]]["title"] + "\n" + jobs_map[r["doc_id"]]["description"]))} for r in docs
    ])
    write_jsonl(EVAL / "predictions_primary.jsonl", [
        {"doc_id": r["doc_id"], "skills": sorted(primary_sets[i])} for i, r in enumerate(docs)
    ])
    if "llm_1_5b" in methods:
        write_jsonl(EVAL / "predictions_llm_1.5b.jsonl", [
            {"doc_id": r["doc_id"], "skills": sorted(small_map[r["doc_id"]].get("skills") or []),
             "role": small_map[r["doc_id"]].get("role")} for r in docs
        ])

    tables = ROOT / "reports" / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    with (tables / "eval_methods.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["method", "micro_precision", "micro_recall", "micro_f1", "macro_f1", "tp", "fp", "fn"])
        for name, m in metrics.items():
            writer.writerow([name, m["micro_precision"], m["micro_recall"], m["micro_f1"], m["macro_f1"], m["tp"], m["fp"], m["fn"]])
    with (tables / "eval_per_label.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["skill_id", "skill", "support", "llm_precision", "llm_recall", "llm_f1",
             "regex_precision", "regex_recall", "regex_f1", "llm_minus_regex_f1"]
        )
        for sid in SKILL_IDS:
            lrow = metrics["llm"]["per_label"][sid]
            rrow = metrics["regex"]["per_label"][sid]
            writer.writerow(
                [sid, SKILL_LABEL[sid], lrow["support"],
                 round(lrow["precision"], 4), round(lrow["recall"], 4), round(lrow["f1"], 4),
                 round(rrow["precision"], 4), round(rrow["recall"], 4), round(rrow["f1"], 4),
                 round(lrow["f1"] - rrow["f1"], 4)]
            )
    with (tables / "eval_role.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["method", "accuracy", "correct", "total"])
        for name, rm in role_metrics.items():
            writer.writerow([name, rm["accuracy"], rm["labels_correct"], rm["labels_total"]])
    with (tables / "eval_per_document.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(per_doc[0].keys()))
        writer.writeheader()
        for row in per_doc:
            row = dict(row)
            row["llm_extra"] = "|".join(row["llm_extra"])
            row["llm_missed"] = "|".join(row["llm_missed"])
            writer.writerow(row)

    out = {
        "generated_at": now_iso(),
        "sample_docs": len(docs),
        "seed": SEED,
        "labels": len(SKILL_IDS),
        "pair_count": len(docs) * len(SKILL_IDS),
        "methods": metrics,
        "bootstrap_95ci_micro_f1": ci,
        "role": role_metrics,
        "ai_related": ai_eval,
        "notes": "micro averages over document-skill pairs; CIs are paired document bootstrap over 2000 replicates.",
    }
    write_json(EVAL / "metrics.json", out)
    print(json.dumps({
        "llm": {k: round(metrics["llm"][k], 3) for k in ("micro_precision", "micro_recall", "micro_f1", "macro_f1")},
        "regex": {k: round(metrics["regex"][k], 3) for k in ("micro_precision", "micro_recall", "micro_f1", "macro_f1")},
        "ci": ci,
        "role": role_metrics,
        "ai": ai_eval,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
