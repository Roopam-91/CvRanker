"""
app.py — Streamlit UI for CV Sorter.
Run with:  streamlit run app.py --server.headless true
"""

import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

from config import DB_PATH
from storage import init_db, load_all_resumes, load_jds

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="CV Sorter — CS[02]",
    page_icon="📄",
    layout="wide",
)
st.title(" CV Sorter ")
st.caption("Smart resume screening — find your best candidates faster")

# ── Cached data ───────────────────────────────────────────────────────────────
@st.cache_data(ttl=60)
def get_resumes():
    init_db()
    return load_all_resumes()


# ── Weighted score helper ─────────────────────────────────────────────────────
WEIGHTS = {"bm25": 0.2, "embedding": 0.3, "llm": 0.5}

def weighted_score(row: dict) -> float:
    total_w, total_s = 0.0, 0.0
    for arm, w in WEIGHTS.items():
        v = row.get(arm)
        if v is not None:
            total_s += v * w
            total_w += w
    return round(total_s / total_w, 2) if total_w > 0 else 0.0


def load_rankings(jd_id: str, min_yr: int) -> pd.DataFrame:
    """Load cached scores for a JD, compute weighted average, apply min_yr filter."""
    conn  = sqlite3.connect(DB_PATH)
    cache = pd.read_sql(
        "SELECT resume_id, arm, score, reason FROM score_cache WHERE jd_id = ?",
        conn, params=(jd_id,)
    )
    names = pd.read_sql(
        "SELECT resume_id, candidate_name, skills, years_exp, role_category FROM resumes",
        conn
    )
    conn.close()

    if cache.empty:
        return pd.DataFrame()

    pivot = cache.pivot_table(
        index="resume_id", columns="arm", values="score", aggfunc="first"
    ).reset_index()

    # Get LLM fit/gaps reason
    llm_reasons = cache[cache["arm"] == "llm"][["resume_id", "reason"]].set_index("resume_id")

    df = pivot.merge(names, on="resume_id")
    df["years_exp"] = pd.to_numeric(df["years_exp"], errors="coerce").fillna(0)
    df = df[df["years_exp"] >= min_yr]

    if df.empty:
        return pd.DataFrame()

    df["Weighted"] = df.apply(
        lambda r: weighted_score({
            "bm25":      r.get("bm25"),
            "embedding": r.get("embedding"),
            "llm":       r.get("llm"),
        }), axis=1
    )

    def _split_reason(rid):
        if rid not in llm_reasons.index:
            return "—", "—"
        reason = llm_reasons.loc[rid, "reason"]
        if " | Gaps:" in reason:
            fit, gaps = reason.split(" | Gaps:", 1)
            return fit.replace("Fit: ", "", 1).strip(), gaps.strip()
        return reason, "—"

    df["Fit"], df["Gaps"] = zip(*df["resume_id"].map(_split_reason))

    df = df.sort_values("Weighted", ascending=False).reset_index(drop=True)
    df.index += 1
    df.index.name = "Rank"

    return df


# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("Controls")

    if st.button("Refresh data", help="Reload resumes and JDs from the database"):
        get_resumes.clear()
        st.rerun()

    jds     = load_jds()
    jd_map  = {jd["title"]: jd for jd in jds}
    jd_sel  = st.selectbox("Select Job Description", list(jd_map.keys()) if jd_map else ["No JDs indexed yet"])
    min_yr  = st.slider("Min Years Experience", 0, 15, 0)

    st.divider()

    rerank_btn = st.button("⚡ Rerank", type="primary",
                           help="Re-ingest new files and re-score if anything changed")

# ── Rerank action ─────────────────────────────────────────────────────────────
if rerank_btn:
    with st.spinner("Re-ingesting files and scoring… this may take a few minutes."):
        result = subprocess.run(
            [sys.executable, "ingest.py"],
            capture_output=True, text=True, cwd=str(Path(__file__).parent)
        )
    if result.returncode == 0:
        st.success("Rerank complete.")
    else:
        st.error("Rerank encountered an error — check terminal for details.")
        st.code(result.stderr[-2000:] if result.stderr else "No error output")
    get_resumes.clear()
    st.rerun()

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2 = st.tabs(["Rankings", "Resume Viewer"])

# ── Tab 1: Rankings ───────────────────────────────────────────────────────────
with tab1:
    if not jd_map:
        st.info("No JDs indexed yet. Add files to job_descriptions/ and click Rerank.")
    else:
        jd      = jd_map[jd_sel]
        jd_id   = jd["jd_id"]
        df      = load_rankings(jd_id, min_yr)

        if df.empty:
            st.info(
                f"No scores found for **{jd_sel}**. "
                "Click **⚡ Rerank** in the sidebar to run scoring."
            )
        else:
            arm_cols = [c for c in ["bm25", "embedding", "llm"] if c in df.columns]
            has_llm  = "llm" in df.columns

            st.markdown(f"### {jd_sel}")
            with st.expander("View Job Description"):
                st.text(jd.get("jd_text", "N/A"))
            st.caption(
                f"Weighted score = BM25×{WEIGHTS['bm25']} + "
                f"Embedding×{WEIGHTS['embedding']} + "
                f"LLM×{WEIGHTS['llm']}  ·  "
                f"🟢 ≥7 strong · 🟡 4–7 partial · 🔴 <4 poor  ·  "
                f"Max score: 10"
            )

            display_cols = ["candidate_name", "Weighted"] + arm_cols + ["Fit", "Gaps"]
            display_df   = df[display_cols].copy()
            display_df.columns = (
                ["Candidate", "Score (/10)"] +
                [c.upper() for c in arm_cols] +
                ["Fit (LLM)", "Gaps (LLM)"]
            )

            def colour_score(val):
                try:
                    v = float(str(val).split("/")[0])
                    if v >= 7:  return "background-color: #d4edda; color: #000000"
                    if v >= 4:  return "background-color: #fff3cd; color: #000000"
                    return "background-color: #f8d7da; color: #000000"
                except Exception:
                    return ""

            score_cols = ["Score (/10)"] + [c.upper() for c in arm_cols]

            def build_html(df):
                rows = []
                headers = "".join(f"<th>{c}</th>" for c in ["Rank"] + list(df.columns))
                rows.append(f"<thead><tr>{headers}</tr></thead>")
                body = []
                for rank, (_, row) in enumerate(df.iterrows(), 1):
                    cells = [f"<td>{rank}</td>"]
                    for col, val in zip(df.columns, row):
                        style = ""
                        if col in score_cols:
                            try:
                                v = float(str(val).split("/")[0]) if val not in (None, "—") else -1
                                if v >= 7:   style = "background-color:#d4edda;color:#000"
                                elif v >= 4: style = "background-color:#fff3cd;color:#000"
                                else:        style = "background-color:#f8d7da;color:#000"
                                val = f"{v:.1f}" if v >= 0 else "—"
                            except Exception:
                                pass
                        cells.append(f'<td style="{style}">{val}</td>')
                    body.append(f"<tr>{''.join(cells)}</tr>")
                rows.append(f"<tbody>{''.join(body)}</tbody>")
                table = "".join(rows)
                return f"""
                <style>
                  .cv-table {{width:100%;border-collapse:collapse;font-size:13px;}}
                  .cv-table th {{background:#333;color:#fff;padding:8px;text-align:left;white-space:nowrap;}}
                  .cv-table td {{padding:8px;border-bottom:1px solid #444;vertical-align:top;word-wrap:break-word;white-space:normal;}}
                  .cv-table tr:hover td {{background:rgba(255,255,255,0.05);}}
                </style>
                <table class="cv-table">{table}</table>"""

            st.markdown(build_html(display_df), unsafe_allow_html=True)

            st.download_button(
                "⬇ Export CSV",
                df.to_csv(),
                f"rankings_{jd_id}.csv",
                "text/csv",
            )

# ── Tab 2: Resume Viewer ──────────────────────────────────────────────────────
with tab2:
    st.subheader("Resume Viewer")
    resumes_all = get_resumes()
    if not resumes_all:
        st.info("No resumes indexed. Click ⚡ Rerank to run ingestion.")
    else:
        options = {
            r["candidate_name"] + " — " + r["filename"]: r
            for r in resumes_all
        }
        sel = st.selectbox("Select candidate", list(options.keys()))
        if sel:
            r = options[sel]
            c1, c2 = st.columns(2)
            with c1:
                st.metric("Candidate",  r["candidate_name"])
                st.metric("Experience", f"{r['years_exp']} years")
                st.metric("Role",       r["role_category"])
            with c2:
                st.write("**Skills:**")
                st.write(", ".join(r["skills"]) or "None extracted")
            st.write("**Summary:**", r["summary"] or "N/A")
            with st.expander("Full Resume Text"):
                st.text(r["raw_text"][:4000])
