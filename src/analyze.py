"""Descriptive statistics, requirement mining and skill clustering."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import silhouette_score

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import CLEAN, EXTRACTED, ROOT, ensure_dirs, now_iso, read_jsonl, write_json, write_jsonl  # noqa: E402
from taxonomy import (  # noqa: E402
    AI_TERMS,
    ROLE_IDS,
    ROLE_LABEL,
    SKILL_IDS,
    SKILL_LABEL,
    SKILLS,
    regex_extract,
    regex_role,
)

TABLES = ROOT / "reports" / "tables"
REPORTS = ROOT / "reports"

CERT_PATTERNS = re.compile(
    r"CISP(?:-PTE|-IRE|-PTS)?|CISAW|CISSP|CISA|CISM|Security\+|CompTIA|CEH|OSCP|OSEP|"
    r"HCIA|HCIP|HCIE|CCNA|CCNP|CCIE|NISP(?:一级|二级)?|等保测评师|信息安全工程师|"
    r"软考|PMP|ITIL|GCIH|GCFA|GCIA",
    re.IGNORECASE,
)
SHIFT_PATTERN = re.compile(r"值班|轮班|倒班|7[×x*]24|7\*24|夜班", re.IGNORECASE)
# Conservative, title-based definition of the target SOC/operations family.
# The model's role label is reported separately; using titles here avoids
# letting a noisy 3B classifier define the target profile.
SOC_TITLE_PATTERN = re.compile(r"安全运营|安全运维|安全监控|安全值守|安全分析|SOC", re.IGNORECASE)
EXPERIENCE_RANGE = re.compile(r"(\d+)\s*[-~—–至]\s*(\d+)\s*年")
EXPERIENCE_YEARS = re.compile(r"(\d+)\s*年(?:以上|及以上|或以上)?[^\n。；;，,]{0,12}(?:经验|经历|工作|从业)")
FRESH_PATTERN = re.compile(r"应届|在校生|无经验|经验不限|202[4-9]\s*届|实习生")
TITLE_ROLE_RULES = [
    ("R09", re.compile(r"AI\s*安全|大模型安全|人工智能安全", re.IGNORECASE)),
    ("R08", re.compile(r"云安全")),
    ("R07", re.compile(r"数据安全|隐私")),
    ("R06", re.compile(r"等保|合规")),
    ("R05", re.compile(r"安全研究|漏洞研究|漏洞分析")),
    ("R01", re.compile(r"渗透|红队|攻防")),
    ("R11", re.compile(r"安全测试|安全测评|软件测评")),
    ("R10", re.compile(r"安全咨询|售前|安全顾问")),
    ("R04", re.compile(r"安全开发|安全研发|应用安全|安全架构|安全平台")),
    ("R02", re.compile(r"安全运营|SOC|安全监控|安全值守|安全分析", re.IGNORECASE)),
    ("R03", re.compile(r"安全运维|系统运维|安全服务")),
    ("R12", re.compile(r"网络工程师|网络运维|网络规划|网络管理员|网络技术支持|网络实施")),
]


def title_role(title: str) -> str:
    for rid, pattern in TITLE_ROLE_RULES:
        if pattern.search(title or ""):
            return rid
    return "R13"


SOFT_PATTERNS = {
    "沟通协作": r"沟通|协作|团队合作|团队协作|配合",
    "学习能力": r"学习能力|持续学习|主动学习|快速学习|自学",
    "责任心/严谨": r"责任心|严谨|细致|认真负责|敬业|踏实",
    "分析解决问题": r"分析问题|解决问题|问题排查|问题分析|逻辑思维|逻辑清晰",
    "文档/报告": r"文档|报告|方案编写|撰写|文字能力|文字功底",
    "抗压/适应": r"抗压|适应能力|能适应|承受压力|吃苦耐劳",
}


def exp_min_years(text: str) -> int | None:
    text = text or ""
    match = EXPERIENCE_RANGE.search(text)
    if match:
        return int(match.group(1))
    match = EXPERIENCE_YEARS.search(text)
    if match:
        return int(match.group(1))
    if FRESH_PATTERN.search(text):
        return 0
    return None


def extract_certs(text: str) -> list[str]:
    return sorted({m.group(0).upper() for m in CERT_PATTERNS.finditer(text or "")})


def extract_soft(text: str) -> list[str]:
    return [name for name, pattern in SOFT_PATTERNS.items() if re.search(pattern, text or "")]


def top_skills(skill_lists: list[list[str]], limit: int = 8) -> list[tuple[str, int, float]]:
    counts = Counter(sid for skills in skill_lists for sid in skills)
    n = max(1, len(skill_lists))
    return [(sid, count, count / n) for sid, count in counts.most_common(limit)]


def main() -> None:
    ensure_dirs()
    TABLES.mkdir(parents=True, exist_ok=True)
    jobs = read_jsonl(CLEAN / "jobs.jsonl")
    extractions = read_jsonl(EXTRACTED / "extractions.jsonl")
    ext_map = {r["doc_id"]: r for r in extractions}
    missing = [r["doc_id"] for r in jobs if r["doc_id"] not in ext_map]
    if missing:
        raise SystemExit(f"Missing LLM extraction for {len(missing)} jobs")

    rows = []
    for job in jobs:
        ext = ext_map[job["doc_id"]]
        text = job["title"] + "\n" + job["description"]
        rows.append(
            {
                **job,
                "llm_skills": ext.get("skills") or [],
                "llm_role": ext.get("role") or "R13",
                "llm_role_label": ROLE_LABEL.get(ext.get("role") or "R13", "其他"),
                "title_role": title_role(job["title"]),
                "title_role_label": ROLE_LABEL.get(title_role(job["title"]), "其他"),
                "llm_ai_related": bool(ext.get("ai_related")),
                "regex_skills": regex_extract(text),
                "regex_role": regex_role(text),
                "ai_text_signal": bool(AI_TERMS.search(text)),
                "exp_min_years": exp_min_years(job["description"]),
                "certs": extract_certs(job["description"]),
                "soft": extract_soft(job["description"]),
                "shift_work": bool(SHIFT_PATTERN.search(job["description"])),
                "soc_title": bool(SOC_TITLE_PATTERN.search(job["title"])),
            }
        )
    df = pd.DataFrame(rows)
    df["salary_mid_k"] = (df["salary_min_k"].fillna(df["salary_max_k"]) + df["salary_max_k"].fillna(df["salary_min_k"])) / 2
    # The NCSS monthly-pay field contains 0 and a few sub-1K values that are
    # not credible monthly salaries.  Treat <=1K as missing for descriptive
    # salary statistics only; keep the raw fields in data/clean.
    df["salary_effective_k"] = df["salary_mid_k"].where(df["salary_mid_k"] > 1)
    df["n_llm_skills"] = df["llm_skills"].map(len)
    df["n_regex_skills"] = df["regex_skills"].map(len)

    # Basic distributions.
    df["track"].value_counts().rename_axis("track").reset_index(name="docs").to_csv(TABLES / "track_distribution.csv", index=False, encoding="utf-8-sig")
    df["degree"].fillna("未说明").replace("", "未说明").value_counts().rename_axis("degree").reset_index(name="docs").to_csv(TABLES / "education_distribution.csv", index=False, encoding="utf-8-sig")
    df["province"].fillna("未说明").replace("", "未说明").value_counts().head(20).rename_axis("province").reset_index(name="docs").to_csv(TABLES / "province_distribution.csv", index=False, encoding="utf-8-sig")
    df["llm_role_label"].value_counts().rename_axis("role").reset_index(name="docs").to_csv(TABLES / "role_distribution.csv", index=False, encoding="utf-8-sig")
    df["title_role_label"].value_counts().rename_axis("role").reset_index(name="docs").to_csv(TABLES / "title_role_distribution.csv", index=False, encoding="utf-8-sig")

    # Skill frequency (LLM and regex) with percentages.
    skill_rows = []
    n = len(df)
    llm_counts = Counter(sid for skills in df["llm_skills"] for sid in skills)
    regex_counts = Counter(sid for skills in df["regex_skills"] for sid in skills)
    for sid in SKILL_IDS:
        skill_rows.append(
            {
                "skill_id": sid,
                "skill": SKILL_LABEL[sid],
                "llm_docs": llm_counts.get(sid, 0),
                "llm_pct": round(100 * llm_counts.get(sid, 0) / n, 1),
                "regex_docs": regex_counts.get(sid, 0),
                "regex_pct": round(100 * regex_counts.get(sid, 0) / n, 1),
            }
        )
    skill_freq = pd.DataFrame(skill_rows).sort_values("llm_docs", ascending=False)
    skill_freq.to_csv(TABLES / "skill_frequency.csv", index=False, encoding="utf-8-sig")

    # Track comparison.
    track_rows = []
    for track, sub in df.groupby("track"):
        for sid in SKILL_IDS:
            count = sum(sid in s for s in sub["llm_skills"])
            track_rows.append({"track": track, "skill_id": sid, "skill": SKILL_LABEL[sid], "docs": len(sub), "count": count, "pct": round(100 * count / max(1, len(sub)), 1)})
    pd.DataFrame(track_rows).to_csv(TABLES / "skill_by_track.csv", index=False, encoding="utf-8-sig")

    # Role top skills.
    role_rows = []
    for role, sub in df.groupby("llm_role_label"):
        for sid, count, share in top_skills(sub["llm_skills"].tolist(), 8):
            role_rows.append({"role": role, "docs": len(sub), "skill_id": sid, "skill": SKILL_LABEL[sid], "count": count, "pct": round(100 * share, 1)})
    pd.DataFrame(role_rows).to_csv(TABLES / "role_top_skills.csv", index=False, encoding="utf-8-sig")

    # Salary and AI signals.
    salary_by_track = (
        df.groupby("track")["salary_effective_k"].agg(["count", "median", "mean", "min", "max"]).reset_index()
    )
    salary_by_track.to_csv(TABLES / "salary_by_track.csv", index=False, encoding="utf-8-sig")
    salary_by_role = (
        df.groupby("llm_role_label")["salary_effective_k"].agg(["count", "median", "mean"]).sort_values("count", ascending=False).reset_index()
    )
    salary_by_role.to_csv(TABLES / "salary_by_role.csv", index=False, encoding="utf-8-sig")

    ai_rows = []
    for dim in ("track", "llm_role_label"):
        for value, sub in df.groupby(dim):
            ai_rows.append(
                {
                    "dimension": "track" if dim == "track" else "role",
                    "value": value,
                    "docs": len(sub),
                    "ai_text_docs": int(sub["ai_text_signal"].sum()),
                    "ai_text_pct": round(100 * sub["ai_text_signal"].mean(), 1),
                    "ai_model_docs": int(sub["llm_ai_related"].sum()),
                    "ai_model_pct": round(100 * sub["llm_ai_related"].mean(), 1),
                }
            )
    pd.DataFrame(ai_rows).to_csv(TABLES / "ai_signal_by_group.csv", index=False, encoding="utf-8-sig")

    # Certifications and experience.
    cert_counter = Counter(cert for certs in df["certs"] for cert in certs)
    pd.DataFrame([{"cert": cert, "docs": count, "pct": round(100 * count / n, 1)} for cert, count in cert_counter.most_common()]).to_csv(
        TABLES / "certification_frequency.csv", index=False, encoding="utf-8-sig"
    )
    experience_rows = []
    for value, sub in df.groupby("exp_min_years", dropna=False):
        label = "未说明" if pd.isna(value) else f"{int(value)}年"
        experience_rows.append({"min_years": label, "docs": len(sub), "pct": round(100 * len(sub) / n, 1)})
    pd.DataFrame(experience_rows).to_csv(TABLES / "experience_distribution.csv", index=False, encoding="utf-8-sig")

    soft_counter = Counter(item for items in df["soft"] for item in items)
    pd.DataFrame([{"soft_skill": key, "docs": count, "pct": round(100 * count / n, 1)} for key, count in soft_counter.most_common()]).to_csv(
        TABLES / "soft_skill_frequency.csv", index=False, encoding="utf-8-sig"
    )

    # Skill co-occurrence (Jaccard).
    present = {sid: np.array([sid in s for s in df["llm_skills"]]) for sid in SKILL_IDS}
    pair_rows = []
    for i, a in enumerate(SKILL_IDS):
        for b in SKILL_IDS[i + 1 :]:
            both = int(np.sum(present[a] & present[b]))
            union = int(np.sum(present[a] | present[b]))
            if both:
                pair_rows.append({"a": a, "b": b, "skill_a": SKILL_LABEL[a], "skill_b": SKILL_LABEL[b], "both": both, "jaccard": round(both / union, 3) if union else 0})
    pair_df = pd.DataFrame(pair_rows).sort_values(["jaccard", "both"], ascending=False)
    pair_df.head(80).to_csv(TABLES / "skill_pairs.csv", index=False, encoding="utf-8-sig")

    # Skill clusters: Ward clustering on the 30-dimensional binary skill
    # vectors.  A pure Jaccard-distance cut collapsed into one giant cluster
    # because the 3B model output is dense (mean 4.4 skills/doc); Ward at least
    # separates the offensive, systems and governance groups.  One large
    # "generalist" cluster remains, which is itself evidence of over-broad
    # model labels and is disclosed in the report.
    n_skill_clusters = 5 if len(SKILL_IDS) >= 5 else 2
    skill_matrix = np.array([[1 if sid in skills else 0 for skills in df["llm_skills"]] for sid in SKILL_IDS], dtype=float)
    skill_model = AgglomerativeClustering(n_clusters=n_skill_clusters, metric="euclidean", linkage="ward")
    skill_labels = skill_model.fit_predict(skill_matrix)
    skill_cluster_rows = [
        {"cluster": int(label), "skill_id": sid, "skill": SKILL_LABEL[sid]} for sid, label in zip(SKILL_IDS, skill_labels)
    ]
    pd.DataFrame(skill_cluster_rows).sort_values(["cluster", "skill_id"]).to_csv(
        TABLES / "skill_clusters.csv", index=False, encoding="utf-8-sig"
    )

    # JD clusters from the model's 30-dimensional skill profile.
    X = np.array([[1 if sid in skills else 0 for sid in SKILL_IDS] for skills in df["llm_skills"]], dtype=float)
    cluster_meta = {"k_candidates": []}
    best = None
    for k in range(3, 8):
        if k >= len(df):
            continue
        model = KMeans(n_clusters=k, random_state=20261227, n_init=20)
        labels = model.fit_predict(X)
        sizes = np.bincount(labels)
        silhouette = float(silhouette_score(X, labels)) if len(set(labels)) > 1 else 0.0
        valid = sizes.min() >= 8 and sizes.max() / len(df) <= 0.60
        cluster_meta["k_candidates"].append({"k": k, "silhouette": round(silhouette, 3), "sizes": sizes.tolist(), "valid": bool(valid)})
        if valid and (best is None or silhouette > best[0]):
            best = (silhouette, k, labels)
    if best is None:
        model = KMeans(n_clusters=4, random_state=20261227, n_init=20)
        labels = model.fit_predict(X)
        best = (float(silhouette_score(X, labels)), 4, labels)
    silhouette, k, labels = best
    df["jd_cluster"] = labels
    cluster_rows = []
    for cid in sorted(set(labels)):
        sub = df[df["jd_cluster"] == cid]
        stats = top_skills(sub["llm_skills"].tolist(), 8)
        cluster_rows.append(
            {
                "cluster": f"JC{int(cid)+1}",
                "docs": len(sub),
                "share": round(100 * len(sub) / len(df), 1),
                "top_skills": "；".join(f"{SKILL_LABEL[sid]} {round(100*share,1)}%" for sid, _, share in stats),
                "roles": "；".join(f"{k}:{v}" for k, v in sub["llm_role_label"].value_counts().head(3).items()),
            }
        )
    cluster_summary = pd.DataFrame(cluster_rows)
    cluster_summary.to_csv(TABLES / "jd_cluster_summary.csv", index=False, encoding="utf-8-sig")
    df[["doc_id", "title", "track", "llm_role_label", "jd_cluster"]].to_csv(TABLES / "jd_clusters.csv", index=False, encoding="utf-8-sig")
    write_json(TABLES / "jd_cluster_model.json", {"k": k, "silhouette": round(silhouette, 3), "candidates": cluster_meta["k_candidates"]})

    # Requirement summary for the overall sample and target role (SOC).
    def requirement_block(sub: pd.DataFrame) -> dict:
        return {
            "docs": len(sub),
            "degree": sub["degree"].fillna("未说明").replace("", "未说明").value_counts().to_dict(),
            "experience": (
                sub["exp_min_years"].map(lambda x: "未说明" if pd.isna(x) else f"{int(x)}年").value_counts().to_dict()
            ),
            "certifications": Counter(cert for certs in sub["certs"] for cert in certs).most_common(10),
            "shift_work_docs": int(sub["shift_work"].sum()),
            "shift_work_pct": round(100 * sub["shift_work"].mean(), 1) if len(sub) else 0.0,
            "ai_text_pct": round(100 * sub["ai_text_signal"].mean(), 1) if len(sub) else 0.0,
            "internship_pct": round(100 * sub["is_internship"].mean(), 1) if len(sub) else 0.0,
            "top_skills": [
                {"skill_id": sid, "skill": SKILL_LABEL[sid], "docs": count, "pct": round(100 * count / len(sub), 1)}
                for sid, count in Counter(sid for skills in sub["llm_skills"] for sid in skills).most_common(10)
            ],
        }

    target = df[df["soc_title"]]
    target_requirements = requirement_block(target)
    target[["doc_id", "title", "province", "degree", "salary_text", "exp_min_years", "certs", "llm_skills"]].to_csv(
        TABLES / "target_soc_jobs.csv", index=False, encoding="utf-8-sig"
    )
    write_json(TABLES / "target_role_profile.json", target_requirements)

    summary = {
        "generated_at": now_iso(),
        "docs": len(df),
        "tracks": df["track"].value_counts().to_dict(),
        "date_min": str(df["publish_date"].min()),
        "date_max": str(df["publish_date"].max()),
        "description_chars_median": int(df["description_chars"].median()),
        "degree": df["degree"].fillna("未说明").replace("", "未说明").value_counts().to_dict(),
        "internship_pct": round(100 * df["is_internship"].mean(), 1),
        "salary_median_by_track": df.groupby("track")["salary_effective_k"].median().round(2).to_dict(),
        "salary_summary": {
            "criterion": "salary_mid_k > 1 (K/month); raw fields remain in data/clean",
            "count": int(df["salary_effective_k"].notna().sum()),
            "median": round(float(df["salary_effective_k"].median()), 2),
        },
        "llm_role_distribution": df["llm_role_label"].value_counts().to_dict(),
        "title_role_distribution": df["title_role_label"].value_counts().to_dict(),
        "llm_skills_per_doc_mean": round(float(df["n_llm_skills"].mean()), 2),
        "ai_text_signal_pct": round(100 * df["ai_text_signal"].mean(), 1),
        "ai_model_pct": round(100 * df["llm_ai_related"].mean(), 1),
        "skill_top10": skill_freq.head(10)[["skill_id", "skill", "llm_docs", "llm_pct"]].to_dict(orient="records"),
        "role_top_skills": role_rows,
        "skill_clusters": skill_cluster_rows,
        "jd_cluster_k": k,
        "jd_cluster_silhouette": round(silhouette, 3),
        "target_role": "安全运营/SOC",
        "target_definition": "title matches 安全运营|安全运维|安全监控|安全值守|安全分析|SOC",
        "target_docs": len(target),
        "target_requirements": target_requirements,
        "regex_skill_frequency_top10": skill_freq.head(10)[["skill_id", "skill", "regex_docs", "regex_pct"]].to_dict(orient="records"),
    }
    write_json(REPORTS / "summary_stats.json", summary)
    # Round-trip through pandas JSON so numpy scalars/lists are serialisable.
    feature_rows = json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso"))
    write_jsonl(REPORTS / "jobs_with_features.jsonl", feature_rows)

    print(json.dumps({
        "docs": len(df),
        "tracks": summary["tracks"],
        "target_docs": len(target),
        "top_skills": summary["skill_top10"][:5],
        "jd_clusters": cluster_summary.to_dict(orient="records"),
        "ai_text_pct": summary["ai_text_signal_pct"],
        "ai_model_pct": summary["ai_model_pct"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
