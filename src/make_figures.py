"""Generate publication-ready figures from the computed tables."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import ROOT, read_jsonl  # noqa: E402
from taxonomy import SKILL_IDS, SKILL_LABEL  # noqa: E402

FIG = ROOT / "reports" / "figures"
TABLES = ROOT / "reports" / "tables"
REPORTS = ROOT / "reports"

NAVY = "#123B5C"
TEAL = "#2A9D8F"
GOLD = "#C9A227"
CORAL = "#D95D39"
BLUE = "#4C78A8"
LIGHT = "#E9F1F5"
GREY = "#5B6770"

plt.rcParams.update(
    {
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
        "axes.unicode_minus": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#B8C4CE",
        "axes.labelcolor": NAVY,
        "text.color": NAVY,
        "xtick.color": GREY,
        "ytick.color": GREY,
        "axes.titleweight": "bold",
        "axes.titlesize": 14,
        "font.size": 10,
    }
)


def save(fig, name: str) -> None:
    fig.savefig(FIG / name, dpi=190, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


def style(ax, grid_axis: str = "x") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, color="#DCE6EC", linewidth=0.8, alpha=0.8)
    ax.set_axisbelow(True)


def fig_role() -> None:
    df = pd.read_csv(TABLES / "role_distribution.csv")
    df = df.sort_values("docs", ascending=True)
    fig, ax = plt.subplots(figsize=(9.2, 6.0))
    colors = [TEAL if r == "安全运营/SOC" else NAVY for r in df["role"]]
    bars = ax.barh(df["role"], df["docs"], color=colors, height=0.68)
    for bar, value in zip(bars, df["docs"]):
        ax.text(value + 1.0, bar.get_y() + bar.get_height() / 2, str(int(value)), va="center", fontsize=9)
    ax.set_xlabel("JD 数（条）")
    ax.set_title("图 1　岗位方向分布（Qwen2.5-3B 单标签）", loc="left")
    ax.set_xlim(0, df["docs"].max() * 1.16)
    style(ax, "x")
    fig.text(0.01, 0.99, "N=203；每个 JD 只取一个主方向；方向由本地模型判定。", fontsize=8.5, color=GREY)
    save(fig, "fig01_role_distribution.png")


def fig_skills() -> None:
    df = pd.read_csv(TABLES / "skill_frequency.csv").head(16).sort_values("llm_pct", ascending=True)
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(10.5, 7.0))
    ax.barh(y + 0.20, df["llm_pct"], height=0.38, color=NAVY, label="Qwen2.5-3B")
    ax.barh(y - 0.20, df["regex_pct"], height=0.38, color=GOLD, label="正则 baseline")
    for yy, v in zip(y + 0.20, df["llm_pct"]):
        ax.text(v + 1, yy, f"{v:.0f}%", va="center", fontsize=8)
    ax.set_yticks(y)
    ax.set_yticklabels(df["skill"])
    ax.set_xlabel("出现率（占全部 JD，%）")
    ax.set_title("图 2　Top 16 硬技能出现率：本地模型 vs 正则 baseline", loc="left")
    ax.set_xlim(0, max(df["regex_pct"].max(), df["llm_pct"].max()) + 12)
    ax.legend(frameon=False, loc="lower right")
    style(ax, "x")
    save(fig, "fig02_skill_frequency.png")


def fig_track_heatmap() -> None:
    freq = pd.read_csv(TABLES / "skill_frequency.csv")
    top = freq.head(16)["skill"].tolist()
    by = pd.read_csv(TABLES / "skill_by_track.csv")
    pivot = by.pivot_table(index="skill", columns="track", values="pct", aggfunc="first")
    pivot = pivot.reindex(top)
    for col in ("security", "network"):
        if col not in pivot:
            pivot[col] = 0
    pivot = pivot[["security", "network"]]
    fig, ax = plt.subplots(figsize=(6.8, 8.2))
    im = ax.imshow(pivot.values, aspect="auto", cmap="Blues", vmin=0, vmax=100)
    ax.set_xticks([0, 1])
    ax.set_xticklabels(["安全类\n(188)", "网络类\n(15)"])
    ax.set_yticks(range(len(pivot.index)))
    ax.set_yticklabels(pivot.index)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            val = pivot.values[i, j]
            ax.text(j, i, f"{val:.0f}%", ha="center", va="center", fontsize=8.5, color="white" if val > 55 else NAVY)
    ax.set_title("图 3　安全类与网络类 JD 的技能画像", loc="left")
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.04)
    cbar.set_label("出现率（%）")
    save(fig, "fig03_track_skill_heatmap.png")


def fig_ai() -> None:
    df = pd.read_csv(TABLES / "ai_signal_by_group.csv")
    track = df[df["dimension"] == "track"].copy()
    track["value"] = track["value"].map({"security": "安全类", "network": "网络类"}).fillna(track["value"])
    role = df[df["dimension"] == "role"].fillna("未说明")
    role = role.sort_values("docs", ascending=False).head(8).sort_values("docs", ascending=True)
    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.4), gridspec_kw={"width_ratios": [1, 2.1]})
    for ax, data, title in zip(axes, [track, role], ["按轨道", "按岗位方向（按样本量 Top 8）"]):
        y = np.arange(len(data))
        ax.barh(y + 0.18, data["ai_text_pct"], height=0.34, color=TEAL, label="关键词（含 AI/LLM 安全）")
        ax.barh(y - 0.18, data["ai_model_pct"], height=0.34, color=NAVY, label="模型 ai_related")
        ax.set_yticks(y)
        ax.set_yticklabels(data["value"])
        ax.set_xlim(0, 100)
        ax.set_xlabel("占该组 JD 的百分比（%）")
        ax.set_title(title, loc="left", fontsize=11)
        style(ax, "x")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.55, 1.02))
    fig.suptitle("图 4　“大模型时代”的 AI 安全信号", x=0.01, ha="left", fontsize=14, fontweight="bold")
    save(fig, "fig04_ai_signal.png")


def fig_eval() -> None:
    metrics = json.loads((ROOT / "data/eval/metrics.json").read_text(encoding="utf-8"))
    methods = metrics["methods"]
    labels = {
        "llm": "Qwen2.5-3B",
        "regex": "正则 baseline",
        "hybrid_union": "并集 hybrid",
        "llm_1_5b": "Qwen2.5-1.5B",
        "llm_primary_before_empty_recovery": "3B（空值恢复前）",
    }
    keys = [k for k in ("llm", "llm_1_5b", "regex", "hybrid_union", "llm_primary_before_empty_recovery") if k in methods]
    x = np.arange(len(keys))
    width = 0.24
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    for idx, (metric, color, off) in enumerate([("micro_precision", TEAL, -width), ("micro_recall", GOLD, 0), ("micro_f1", NAVY, width)]):
        vals = [metrics["methods"][k][metric] for k in keys]
        ax.bar(x + off, vals, width=width, color=color, label=metric.replace("micro_", "").capitalize())
        for xx, v in zip(x + off, vals):
            ax.text(xx, v + 0.012, f"{v:.2f}", ha="center", fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels([labels[k] for k in keys], rotation=12, ha="right")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("micro score")
    ax.set_title("图 5　40 条金标上的技能抽取评测", loc="left")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.02))
    style(ax, "y")
    save(fig, "fig05_eval_metrics.png")


def fig_per_label() -> None:
    metrics = json.loads((ROOT / "data/eval/metrics.json").read_text(encoding="utf-8"))
    rows = []
    for sid in SKILL_IDS:
        l = metrics["methods"]["llm"]["per_label"][sid]
        r = metrics["methods"]["regex"]["per_label"][sid]
        if l["support"] > 0:
            rows.append({"skill": SKILL_LABEL[sid], "support": l["support"], "llm": l["f1"], "regex": r["f1"]})
    df = pd.DataFrame(rows).sort_values(["support", "llm"], ascending=True).tail(16)
    y = np.arange(len(df))
    fig, ax = plt.subplots(figsize=(9.8, 6.8))
    ax.barh(y + 0.18, df["llm"], height=0.34, color=NAVY, label="Qwen2.5-3B")
    ax.barh(y - 0.18, df["regex"], height=0.34, color=GOLD, label="正则 baseline")
    ax.set_yticks(y)
    ax.set_yticklabels(df["skill"])
    ax.set_xlim(0, 1.02)
    ax.set_xlabel("F1")
    ax.set_title("图 6　标签级 F1：按金标支持数取 Top 16", loc="left")
    ax.legend(frameon=False, loc="lower right")
    style(ax, "x")
    save(fig, "fig06_eval_per_label.png")


def fig_clusters() -> None:
    rows = read_jsonl(REPORTS / "jobs_with_features.jsonl")
    jobs = pd.read_csv(TABLES / "jd_clusters.csv")
    freq = pd.read_csv(TABLES / "skill_frequency.csv").head(14)["skill"].tolist()
    skill_to_name = {sid: SKILL_LABEL[sid] for sid in SKILL_IDS}
    data = []
    labels = sorted(jobs["jd_cluster"].unique())
    for cid in labels:
        ids = set(jobs[jobs["jd_cluster"] == cid]["doc_id"])
        subset = [r for r in rows if r["doc_id"] in ids]
        row = []
        for name in freq:
            sid = next(k for k, v in skill_to_name.items() if v == name)
            row.append(100 * sum(sid in r["llm_skills"] for r in subset) / max(1, len(subset)))
        data.append(row)
    mat = np.array(data).T
    fig, ax = plt.subplots(figsize=(8.6, 8.0))
    im = ax.imshow(mat, aspect="auto", cmap="YlGnBu", vmin=0, vmax=100)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([f"JC{int(c)+1}" for c in labels])
    ax.set_yticks(range(len(freq)))
    ax.set_yticklabels(freq)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, f"{mat[i, j]:.0f}", ha="center", va="center", fontsize=7.5, color="white" if mat[i, j] > 55 else NAVY)
    ax.set_title("图 7　JD 技能画像簇（KMeans）", loc="left")
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.04)
    cbar.set_label("簇内出现率（%）")
    save(fig, "fig07_jd_clusters.png")


def fig_cooccurrence() -> None:
    rows = read_jsonl(REPORTS / "jobs_with_features.jsonl")
    top = pd.read_csv(TABLES / "skill_frequency.csv").head(15)
    ids = top["skill_id"].tolist()
    names = top["skill"].tolist()
    matrix = np.eye(len(ids))
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            b = ids[j]
            both = sum(a in r["llm_skills"] and b in r["llm_skills"] for r in rows)
            union = sum(a in r["llm_skills"] or b in r["llm_skills"] for r in rows)
            matrix[i, j] = matrix[j, i] = both / union if union else 0.0
    fig, ax = plt.subplots(figsize=(11.0, 9.5))
    im = ax.imshow(matrix, cmap="BuPu", vmin=0, vmax=1)
    ax.set_xticks(range(len(names)))
    ax.set_yticks(range(len(names)))
    ax.set_xticklabels(names, rotation=55, ha="right", fontsize=7.5)
    ax.set_yticklabels(names, fontsize=7.5)
    for i in range(len(names)):
        for j in range(len(names)):
            if i != j and matrix[i, j] >= 0.25:
                ax.text(j, i, f"{matrix[i, j]:.2f}", ha="center", va="center", fontsize=6.5, color="white" if matrix[i, j] > 0.55 else NAVY)
    ax.set_title("图 8　Top 15 技能共现网络（Jaccard）", loc="left")
    fig.colorbar(im, ax=ax, fraction=0.045, pad=0.04)
    save(fig, "fig08_skill_cooccurrence.png")


def fig_salary() -> None:
    rows = read_jsonl(REPORTS / "jobs_with_features.jsonl")
    df = pd.DataFrame(rows)
    df = df.dropna(subset=["salary_effective_k"])
    if len(df) < 10:
        return
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2), gridspec_kw={"width_ratios": [1, 1.7]})
    track_order = [t for t in ("security", "network") if t in set(df["track"])]
    data = [df[df["track"] == t]["salary_effective_k"].values for t in track_order]
    bp = axes[0].boxplot(data, patch_artist=True, widths=0.55, showfliers=False)
    for patch, color in zip(bp["boxes"], [NAVY, TEAL]):
        patch.set_facecolor(color)
        patch.set_alpha(0.8)
    for i, t in enumerate(track_order):
        vals = data[i]
        axes[0].scatter(np.full(len(vals), i + 1) + np.random.normal(0, 0.05, len(vals)), vals, s=8, color=GREY, alpha=0.45)
        axes[0].text(i + 1, max(vals) + 1, f"n={len(vals)}", ha="center", fontsize=8)
    axes[0].set_xticklabels(["安全类", "网络类"][: len(track_order)])
    axes[0].set_ylabel("月薪中位估计（K/月）")
    axes[0].set_title("按轨道", loc="left", fontsize=11)
    style(axes[0], "y")
    degree = df.groupby("degree")["salary_effective_k"].agg(["count", "median"]).sort_values("count", ascending=False).head(4).sort_values("median", ascending=True)
    y = np.arange(len(degree))
    axes[1].barh(y, degree["median"], color=GOLD, height=0.62)
    axes[1].set_yticks(y)
    axes[1].set_yticklabels(degree.index)
    axes[1].set_xlabel("月薪中位数（K/月）")
    axes[1].set_title("按学历（样本量 Top 4）", loc="left", fontsize=11)
    for yy, v, n in zip(y, degree["median"], degree["count"]):
        axes[1].text(v + 0.15, yy, f"{v:.1f}K (n={n})", va="center", fontsize=8)
    axes[1].set_xlim(0, degree["median"].max() * 1.35)
    style(axes[1], "x")
    fig.suptitle("图 9　薪资区间的描述性统计（平台月薪字段，n=144）", x=0.01, ha="left", fontsize=14, fontweight="bold")
    save(fig, "fig09_salary.png")


def fig_roadmap() -> None:
    phases = [
        ("阶段 0", "0–4 周", "基础与诊断", "网络/抓包、Linux、Python、Git", "3 份实验记录 + 1 个日志解析器"),
        ("阶段 1", "5–12 周", "SOC L1 与检测", "SIEM、日志\nMITRE ATT&CK、Sigma", "10 条检测规则 + 5 份研判报告"),
        ("阶段 2", "13–18 周", "应急响应与自动化", "NIST SP 800-61r3\nPlaybook、SOAR", "3 个 Playbook + 自动化 Demo"),
        ("阶段 3", "19–26 周", "AI 时代安全运营", "本地 LLM\nOWASP LLM Top 10、评估", "SOC 助手 + LLM 安全实验 + 评估集"),
        ("阶段 4", "27–32 周", "毕业设计与求职", "端到端项目、作品集、面试", "Capstone + Demo + 作品集"),
    ]
    fig, ax = plt.subplots(figsize=(14.5, 6.2))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")
    ax.set_title("图 10　安全运营（SOC）→ AI 安全运营：32 周学习路径", loc="left", fontsize=16, fontweight="bold", pad=16)
    colors = ["#DCEAF2", "#CBE5E0", "#DDE8D5", "#F3E7C9", "#E9DDE8"]
    for i, (phase, weeks, title, content, output) in enumerate(phases):
        x = 0.25 + i * 1.95
        box = FancyBboxPatch((x, 5.2), 1.62, 2.9, boxstyle="round,pad=0.10,rounding_size=0.14", linewidth=0, facecolor=colors[i])
        ax.add_patch(box)
        ax.text(x + 0.81, 7.65, phase, ha="center", va="center", fontsize=11, color=GREY, fontweight="bold")
        ax.text(x + 0.81, 7.18, weeks, ha="center", va="center", fontsize=11, color=NAVY)
        ax.text(x + 0.81, 6.55, title, ha="center", va="center", fontsize=10.5, fontweight="bold")
        ax.text(x + 0.81, 5.75, content, ha="center", va="center", fontsize=7.6, color=GREY, linespacing=1.5)
        ax.text(x + 0.81, 4.20, "可验证产出", ha="center", va="center", fontsize=8.2, color=GOLD, fontweight="bold")
        ax.text(x + 0.81, 3.55, output, ha="center", va="center", fontsize=8.0, color=NAVY)
        if i < len(phases) - 1:
            arrow = FancyArrowPatch((x + 1.72, 6.65), (x + 1.92, 6.65), arrowstyle="-|>", mutation_scale=14, linewidth=1.4, color=TEAL)
            ax.add_patch(arrow)
    ax.text(0.25, 1.55, "评价原则：每阶段以可复现产出验收；所有攻防实验仅在本人隔离环境或明确授权靶场进行。", fontsize=9.5, color=GREY)
    save(fig, "fig10_learning_roadmap.png")


def main() -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    fig_role()
    fig_skills()
    fig_track_heatmap()
    fig_ai()
    fig_eval()
    fig_per_label()
    fig_clusters()
    fig_cooccurrence()
    fig_salary()
    fig_roadmap()


if __name__ == "__main__":
    main()
