"""
evaluate.py — Spearman rank correlation vs ground truth + visualisations.

IMPORTANT: fill in GROUND_TRUTH below after running ingest.py.
Read the summary table printed by ingest.py, then rank resumes manually
per JD (best fit first). This takes ~20 minutes and is critical for evaluation.

Run directly:
    python evaluate.py
"""

import logging
import sys
from pathlib import Path
from typing import Optional

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from scipy.stats import spearmanr

from config import CHARTS_DIR
from storage import init_db, load_all_resumes, load_scores, load_jds

log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# GROUND TRUTH — fill in after running ingest.py
# List filenames in YOUR preferred rank order (best fit first) per JD.
# Filenames look like: "46260230_INFORMATION-TECHNOLOGY.txt"
# Check the summary table printed by ingest.py for exact filenames.
# ─────────────────────────────────────────────────────────────────────────────
GROUND_TRUTH: dict[str, list[str]] = {
    "jd_it": [
        # Ranked best → worst fit for Senior Software/IT Engineer
        # (Java/Python/SQL/Linux/REST API/AWS/CI-CD/Agile, min 4yr)
        "43311839_CONSULTANT.txt",        # 1 — software_engineer 7yr: REST APIs, SQL, Agile, Scrum, SDLC, JSON, GitHub
        "54227873_ENGINEERING.txt",        # 2 — software_engineer 0yr: Python, Java, Linux (skills match, no exp)
        "36856210_INFORMATION-TECHNOLOGY.txt",  # 3 — devops 37yr: Red Hat Linux, network design, Active Directory, RMF
        "21780877_INFORMATION-TECHNOLOGY.txt",  # 4 — devops 28yr: Cisco, LAN, system design, IT infra
        "16899268_INFORMATION-TECHNOLOGY.txt",  # 5 — IT mgmt 25yr: SDLC, web dev mgmt, requirements gathering
        "33241454_INFORMATION-TECHNOLOGY.txt",  # 6 — IT support 9yr: LAN/WAN, Cisco routing, IP addressing
        "91635250_INFORMATION-TECHNOLOGY.txt",  # 7 — IT support 7yr: Cisco, server config, network admin
        "25990239_INFORMATION-TECHNOLOGY.txt",  # 8 — IT training 17yr: networking, VMware, HTML/PHP
        "14206561_ENGINEERING.txt",        # 9 — engineering 20yr: Oracle, some network/server install
        "15139979_ENGINEERING.txt",        # 10 — electrical engineering 20yr, no software
        "44624796_ENGINEERING.txt",        # 11 — facilities engineering 25yr, minimal IT
        "15119529_CONSULTANT.txt",         # 12 — sales/marketing consultant
        "27096471_CONSULTANT.txt",         # 13 — HR consultant
        "16852973_HR.txt",                 # 14 — HR specialist
        "22323967_HR.txt",                 # 15 — HR, some ADP/digital tools
        "33176873_HR.txt",                 # 16 — HR
        "86549455_FINANCE.txt",            # 17 — finance/training
        "74552449_BANKING.txt",            # 18 — banking/finance
        "79041971_BANKING.txt",            # 19 — banking ops
        "11877150_FINANCE.txt",            # 20 — finance, no IT
    ],
    "jd_consultant": [
        # Ranked best → worst fit for IT Business Consultant
        # (Business Analysis/Project Mgmt/ERP/CRM/Stakeholder Mgmt, min 3yr)
        "15119529_CONSULTANT.txt",         # 1 — consultant 12yr: Account Mgmt, B2B, Client QBRs, SOWs, Strategic Planning
        "16899268_INFORMATION-TECHNOLOGY.txt",  # 2 — IT mgmt 25yr: Requirements Gathering, Program Mgmt, SDLC, Process Improvement
        "27096471_CONSULTANT.txt",         # 3 — HR consultant 16yr: ISO 9000, Risk Mgmt, Process Improvement, Vendor Mgmt
        "43311839_CONSULTANT.txt",         # 4 — software consultant 7yr: SDLC, Agile, Scrum, offshore team lead
        "22323967_HR.txt",                 # 5 — HR 14yr: RFI/RFP, Vendor Mgmt, SharePoint, Process Improvement
        "44624796_ENGINEERING.txt",        # 6 — engineering 25yr: Project Mgmt, Process Improvement, Budget Mgmt
        "86549455_FINANCE.txt",            # 7 — finance 7yr: Project Mgmt, Strategic thinking, Risk reduction, Metrics
        "33241454_INFORMATION-TECHNOLOGY.txt",  # 8 — IT 9yr: Project Mgmt, MS Visio/Project, SharePoint
        "14206561_ENGINEERING.txt",        # 9 — engineering 20yr: Vendor Mgmt, Supplier Mgmt, project monitoring
        "21780877_INFORMATION-TECHNOLOGY.txt",  # 10 — IT 28yr: SOW Review, Vendor Coordination, Feasibility Studies
        "15139979_ENGINEERING.txt",        # 11 — engineering 20yr: RFP, Scope of Work, Project Scheduling
        "33176873_HR.txt",                 # 12 — HR 20yr: Strategy, Process Improvement, Budget
        "25990239_INFORMATION-TECHNOLOGY.txt",  # 13 — IT training 17yr: market analysis, quantitative analysis
        "16852973_HR.txt",                 # 14 — HR 24yr: some sales strategy, budgeting
        "91635250_INFORMATION-TECHNOLOGY.txt",  # 15 — IT 7yr: Contract Review, IT Standards
        "36856210_INFORMATION-TECHNOLOGY.txt",  # 16 — IT 37yr: enterprise strategies, product requirements docs
        "54227873_ENGINEERING.txt",        # 17 — 0yr student, no consulting experience
        "74552449_BANKING.txt",            # 18 — 0yr, some business development
        "79041971_BANKING.txt",            # 19 — banking ops 16yr, no consulting
        "11877150_FINANCE.txt",            # 20 — finance, no consulting
    ],
    "jd_hr": [
        # Ranked best → worst fit for HR Technology Specialist
        # (HRIS/Recruitment/Payroll/Employee Relations, min 2yr)
        "33176873_HR.txt",                 # 1 — HR 20yr: HRIS Dev+Impl, Payroll Processing, Recruiting, EEO, FLSA
        "27096471_CONSULTANT.txt",         # 2 — HR consultant 16yr: FMLA, COBRA, ADA, Payroll, Benefits Strategy
        "22323967_HR.txt",                 # 3 — HR 14yr: ADP, Recruitment, Background Checks, New Hire Benefits
        "16852973_HR.txt",                 # 4 — HR 24yr: Employee Relations, Payroll, Benefits Admin, Labor Relations
        "86549455_FINANCE.txt",            # 5 — finance 7yr: Employee Relations, HR Policy, Training & Dev
        "15119529_CONSULTANT.txt",         # 6 — consultant 12yr: Staffing, Onboarding, Recruiting
        "25990239_INFORMATION-TECHNOLOGY.txt",  # 7 — IT training 17yr: curriculum/training design, staff training
        "44624796_ENGINEERING.txt",        # 8 — engineering 25yr: Staff Training, Supervision
        "14206561_ENGINEERING.txt",        # 9 — engineering 20yr: Personnel Mgmt, Training Certification
        "21780877_INFORMATION-TECHNOLOGY.txt",  # 10 — IT 28yr: Personnel Mgmt, Supply Mgmt, Training
        "33241454_INFORMATION-TECHNOLOGY.txt",  # 11 — IT 9yr: Personnel Training, Performance Evaluations
        "15139979_ENGINEERING.txt",        # 12 — engineering 20yr: Personnel Mgmt, Training
        "16899268_INFORMATION-TECHNOLOGY.txt",  # 13 — IT mgmt 25yr: Staff Development, Data Collection
        "36856210_INFORMATION-TECHNOLOGY.txt",  # 14 — IT 37yr: Supervision, minimal HR
        "43311839_CONSULTANT.txt",         # 15 — software dev 7yr: no HR skills
        "91635250_INFORMATION-TECHNOLOGY.txt",  # 16 — IT 7yr: User Training, Mentoring only
        "79041971_BANKING.txt",            # 17 — banking 16yr: Recruiting, Training (minimal)
        "74552449_BANKING.txt",            # 18 — 0yr: Team leadership only
        "54227873_ENGINEERING.txt",        # 19 — 0yr: Leadership/Management, no HR tools
        "11877150_FINANCE.txt",            # 20 — 0yr finance, no HR
    ],
}


# ── Helpers ───────────────────────────────────────────────────────────────────
def ground_truth_ranks(jd_id: str, resumes: list[dict]) -> list[int]:
    order    = GROUND_TRUTH.get(jd_id, [])
    fn_rank  = {fn: i + 1 for i, fn in enumerate(order)}
    default  = len(resumes) + 1  # sentinel: resume not in ground truth list
    return [fn_rank.get(r["filename"], default) for r in resumes]


def arm_ranks(jd_id: str, arm: str, resumes: list[dict]) -> list[int]:
    scores   = load_scores(jd_id, arm)
    rid_rank = {s["resume_id"]: i + 1
                for i, s in enumerate(
                    sorted(scores, key=lambda x: x["score"], reverse=True)
                )}
    worst    = len(resumes) + 1
    return [rid_rank.get(r["resume_id"], worst) for r in resumes]


# ── Main evaluation ───────────────────────────────────────────────────────────
def run_evaluation(resumes: Optional[list[dict]] = None) -> pd.DataFrame:
    init_db()
    if resumes is None:
        resumes = load_all_resumes()

    if not resumes:
        log.error("No resumes. Run ingest.py first.")
        return pd.DataFrame()

    if not any(GROUND_TRUTH.values()):
        log.error(
            "GROUND_TRUTH is empty. "
            "Fill it in evaluate.py before running evaluation."
        )
        return pd.DataFrame()

    arms      = ["bm25", "embedding", "llm"]
    eval_rows = []

    print("=" * 60)
    print("SPEARMAN RANK CORRELATION vs GROUND TRUTH")
    print("=" * 60)

    for jd in load_jds():
        jid = jd["jd_id"]
        gt  = ground_truth_ranks(jid, resumes)

        if all(r == len(resumes) + 1 for r in gt):
            print(f"\n⚠  {jd['title']}: ground truth not set — skipping")
            continue

        corrs = {}
        print(f"\n{jd['title']}")
        for arm in arms:
            ranks       = arm_ranks(jid, arm, resumes)
            rho, pval   = spearmanr(ranks, gt)
            corrs[arm]  = rho
            print(f"  {arm:10s}  ρ = {rho:+.3f}  p = {pval:.3f}")

        best = max(corrs, key=corrs.get)
        print(f"  → Best arm: {best}  ρ = {corrs[best]:+.3f}")

        eval_rows.append({
            "JD":          jd["title"],
            "BM25 ρ":      round(corrs.get("bm25", 0),      3),
            "Embedding ρ": round(corrs.get("embedding", 0), 3),
            "LLM ρ":       round(corrs.get("llm", 0),       3),
            "Best":        best,
        })

    if not eval_rows:
        return pd.DataFrame()

    eval_df = pd.DataFrame(eval_rows)
    print("\n" + "─" * 60)
    print(eval_df.to_string(index=False))

    _plot_results(eval_df)
    _per_jd_candidate_charts(resumes)
    _failure_cases(resumes)

    return eval_df


def _plot_results(eval_df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4))

    # Heatmap
    heat = eval_df.set_index("JD")[["BM25 ρ", "Embedding ρ", "LLM ρ"]]
    sns.heatmap(
        heat, annot=True, fmt=".3f", cmap="RdYlGn",
        vmin=-1, vmax=1, ax=axes[0], linewidths=0.5,
    )
    axes[0].set_title("Spearman ρ per Arm", pad=10)
    axes[0].set_xlabel("")

    # Bar chart
    x, w = range(len(eval_df)), 0.25
    axes[1].bar([i - w for i in x], eval_df["BM25 ρ"],      w,
                label="BM25",      color="#e07b54")
    axes[1].bar([i     for i in x], eval_df["Embedding ρ"], w,
                label="Embedding", color="#5b9bd5")
    axes[1].bar([i + w for i in x], eval_df["LLM ρ"],       w,
                label="LLM",       color="#70ad47")
    axes[1].set_xticks(list(x))
    axes[1].set_xticklabels(eval_df["JD"], rotation=15, ha="right")
    axes[1].axhline(0, color="gray", linewidth=0.5)
    axes[1].set_ylabel("Spearman ρ")
    axes[1].set_title("Arm Comparison", pad=10)
    axes[1].legend()
    axes[1].set_ylim(-1.1, 1.1)

    plt.tight_layout()
    out = Path(CHARTS_DIR) / "evaluation.png"
    plt.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    log.info("Chart saved: %s", out)


def _per_jd_candidate_charts(resumes: list[dict]) -> None:
    """
    For each JD:
      1. Horizontal grouped bar chart — all candidates, all 3 arms, ordered by LLM score.
      2. Printed narrative — top 5 shortlisted (fit) and bottom 5 rejected (gaps).
    """
    ARM_COLORS = {
        "bm25":      "#e07b54",
        "embedding": "#5b9bd5",
        "llm":       "#70ad47",
    }
    TOP_N         = 5
    STRONG_THRESH = 7.0

    for jd in load_jds():
        jid = jd["jd_id"]

        # ── Load scores from cache ─────────────────────────────────────────
        scores_by_arm = {
            arm: {s["resume_id"]: s for s in load_scores(jid, arm)}
            for arm in ("bm25", "embedding", "llm")
        }

        # ── Build per-candidate rows ───────────────────────────────────────
        rows = []
        for r in resumes:
            rid     = r["resume_id"]
            llm_s   = scores_by_arm["llm"].get(rid, {})
            reason  = llm_s.get("reason", "")
            fit, gaps = "", ""
            if " | Gaps: " in reason:
                fit_part, gaps_part = reason.split(" | Gaps: ", 1)
                fit  = fit_part.replace("Fit: ", "").strip()
                gaps = gaps_part.strip()

            rows.append({
                "name":      r["candidate_name"][:22],
                "bm25":      scores_by_arm["bm25"].get(rid, {}).get("score", 0.0),
                "embedding": scores_by_arm["embedding"].get(rid, {}).get("score", 0.0),
                "llm":       llm_s.get("score", 0.0),
                "fit":       fit,
                "gaps":      gaps,
            })

        # Order by LLM score descending
        rows.sort(key=lambda x: x["llm"], reverse=True)

        # ── Chart ─────────────────────────────────────────────────────────
        fig, ax = plt.subplots(figsize=(13, max(7, len(rows) * 0.45)))
        n = len(rows)
        y = list(range(n))
        w = 0.25

        ax.barh([i + w     for i in y], [r["bm25"]      for r in rows],
                w, label="BM25",      color=ARM_COLORS["bm25"],      alpha=0.85)
        ax.barh([i         for i in y], [r["embedding"]  for r in rows],
                w, label="Embedding", color=ARM_COLORS["embedding"], alpha=0.85)
        ax.barh([i - w     for i in y], [r["llm"]        for r in rows],
                w, label="LLM",       color=ARM_COLORS["llm"],       alpha=0.85)

        ax.set_yticks(y)
        ax.set_yticklabels([r["name"] for r in rows], fontsize=9)
        ax.invert_yaxis()
        ax.set_xlim(0, 10.5)
        ax.set_xlabel("Score (0 – 10)")
        ax.set_title(
            f"{jd['title']}\nAll Candidates — Scores by Arm (ordered by LLM)",
            pad=12, fontsize=11,
        )
        ax.axvline(STRONG_THRESH, color="gray", linestyle="--",
                   linewidth=0.8, label=f"Strong threshold ({STRONG_THRESH})")

        # Annotate LLM score on each bar
        for i, r in enumerate(rows):
            ax.text(r["llm"] + 0.1, i - w, f"{r['llm']:.1f}",
                    va="center", fontsize=7.5, color="#2d6a1f")

        ax.legend(loc="lower right", fontsize=9)
        plt.tight_layout()

        out = Path(CHARTS_DIR) / f"candidates_{jid}.png"
        plt.savefig(out, dpi=150, bbox_inches="tight")
        plt.close(fig)
        log.info("Chart saved: %s", out)

        # ── Printed narrative ──────────────────────────────────────────────
        print(f"\n{'═' * 65}")
        print(f"  {jd['title'].upper()}")
        print(f"{'═' * 65}")

        print(f"\n  SHORTLISTED — Top {TOP_N} candidates")
        print(f"  {'─' * 62}")
        for rank, r in enumerate(rows[:TOP_N], 1):
            tag = " ★" if r["llm"] >= STRONG_THRESH else ""
            print(f"  #{rank}  LLM {r['llm']:.1f}  Emb {r['embedding']:.1f}"
                  f"  BM25 {r['bm25']:.1f}  |  {r['name']}{tag}")
            if r["fit"]:
                print(f"       WHY:    {r['fit']}")
            if r["gaps"]:
                print(f"       GAP:    {r['gaps']}")
            print()

        print(f"  NOT SHORTLISTED — Bottom {TOP_N} candidates")
        print(f"  {'─' * 62}")
        for rank, r in enumerate(rows[n - TOP_N:], n - TOP_N + 1):
            print(f"  #{rank}  LLM {r['llm']:.1f}  Emb {r['embedding']:.1f}"
                  f"  BM25 {r['bm25']:.1f}  |  {r['name']}")
            if r["gaps"]:
                print(f"       WHY NOT: {r['gaps']}")
            print()


def _failure_cases(resumes: list[dict]) -> None:
    print("\n" + "─" * 60)
    print("FAILURE CASES — where embedding fails but LLM rescues")
    print("─" * 60)

    for jd in load_jds():
        jid = jd["jd_id"]
        gt  = ground_truth_ranks(jid, resumes)
        if all(r == len(resumes) + 1 for r in gt):
            continue

        emb_r = arm_ranks(jid, "embedding", resumes)
        llm_r = arm_ranks(jid, "llm",       resumes)

        emb_scores = {s["resume_id"]: s
                      for s in load_scores(jid, "embedding")}
        llm_scores = {s["resume_id"]: s
                      for s in load_scores(jid, "llm")}

        print(f"\n{jd['title']}:")
        found = False
        for r, gtr, er, lr in zip(resumes, gt, emb_r, llm_r):
            if abs(er - gtr) - abs(lr - gtr) >= 2:
                found = True
                reason = llm_scores.get(
                    r["resume_id"], {}
                ).get("reason", "")[:120]
                print(
                    f"  {r['candidate_name'][:20]:20s} "
                    f"GT={gtr} | Emb={er} | LLM={lr}"
                )
                print(f"    LLM: {reason}")
        if not found:
            print("  (no significant failures found)")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    run_evaluation()
