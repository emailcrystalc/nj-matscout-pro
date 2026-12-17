"""
NJ MatScout Pro — Dynamic Cloud Web App (Streamlit)
Host FREE forever on Streamlit Community Cloud + GitHub Actions.
Compares Mason Cortacans against any NJ high school wrestler in 120 / 126 / 132 lbs.
"""

import json
import math
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(
    page_title="NJ MatScout Pro — Dynamic Scouting & Predictions",
    page_icon="🤼",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_FILE = Path("nj_matscout_data.json")
TARGET_WEIGHTS = [120, 126, 132]

# Fallback real FloWrestling verified data (used until GitHub Actions populates more NJ wrestlers)
DEFAULT_DATA = [
    {
        "id": "mason-cortacans",
        "name": "Mason Cortacans",
        "aliases": ["Mason Corticans"],
        "school": "Lawrence High School",
        "schoolAliases": ["Lawrence Senior", "Lawrence Senior Boys Wrestling", "Lawrence"],
        "conference": "CVC Colonial",
        "grade": "Fr.",
        "weight": 126,
        "region": "District 22",
        "rankTier": 4,
        "sos": 66,
        "neutralIndex": 74,
        "styleTags": ["Pin Artist", "Bonus-Point Machine"],
        "notes": "Verified from FloWrestling (Dec 2026): 6-0 at 126 lbs — 5 Falls (Blue Devil Classic) + 1 Tech Fall 18-2 (@ Notre Dame).",
        "isSample": False,
        "matches": [
            {"date": "2026-12-09", "opponent": "Brady Johnson", "oppSchool": "Notre Dame", "result": "W", "method": "TF", "detail": "18-2", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Hunter Jackson", "oppSchool": "Bordentown", "result": "W", "method": "Fall", "detail": "2:29", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Dawayne Culbert", "oppSchool": "Willingboro", "result": "W", "method": "Fall", "detail": "2:21", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "William Mcclinton", "oppSchool": "Willingboro", "result": "W", "method": "Fall", "detail": "0:24", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Shiloh Henderson", "oppSchool": "Ewing", "result": "W", "method": "Fall", "detail": "0:24", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Aliyaan Qureshi", "oppSchool": "CJCP", "result": "W", "method": "Fall", "detail": "1:47", "weight": 126, "oppElo": 1500},
        ],
    },
    {
        "id": "allentown-dustin-wilson",
        "name": "Dustin Wilson",
        "aliases": [],
        "school": "Allentown High School",
        "schoolAliases": ["Allentown", "Allentown Boys Wrestling"],
        "conference": "CVC Colonial",
        "grade": "So.",
        "weight": 126,
        "region": "District 22",
        "rankTier": 3,
        "sos": 65,
        "neutralIndex": 70,
        "styleTags": ["CVC Opponent", "2nd Place Ronald Bond"],
        "notes": "Verified from FloWrestling (Dec 2026): 2-1 at 126 lbs — 2nd Place at Ronald Bond Memorial (Fall 0:42 vs Jimmy Boone, L TF 5-25 vs Liam Suydam) + FOR vs Point Pleasant Beach.",
        "isSample": False,
        "matches": [
            {"date": "2026-12-10", "opponent": "PPBH", "oppSchool": "Point Pleasant Beach", "result": "W", "method": "FF", "detail": "Forfeit", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Jimmy Boone", "oppSchool": "Timber Creek", "result": "W", "method": "Fall", "detail": "0:42", "weight": 126, "oppElo": 1500},
            {"date": "2026-12-12", "opponent": "Liam Suydam", "oppSchool": "Moorestown", "result": "L", "method": "TF", "detail": "5-25", "weight": 126, "oppElo": 1500},
        ],
    },
]


def load_wrestlers() -> List[Dict]:
    if DATA_FILE.exists():
        try:
            data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if isinstance(data, list) and len(data) > 0:
                return data
        except Exception:
            pass
    return DEFAULT_DATA


def norm_name(s: str) -> str:
    return "".join(ch for ch in (s or "").lower() if ch.isalnum())


def compute_stats(w: Dict) -> Dict:
    matches = sorted(w.get("matches", []), key=lambda m: m.get("date", ""))
    wins = losses = falls = tfs = mds = decs = others = 0
    elo = 1500.0
    elo_hist = [1500.0]
    K = 32.0

    for m in matches:
        opp_elo = float(m.get("oppElo", 1500) or 1500)
        expected = 1.0 / (1.0 + math.pow(10, (opp_elo - elo) / 400.0))
        res = m.get("result", "W")
        method = m.get("method", "Dec")
        score = 1.0 if res == "W" else 0.0
        mult = 1.0

        if res == "W":
            wins += 1
            if method == "Fall":
                falls += 1
                mult = 1.25
            elif method == "TF":
                tfs += 1
                mult = 1.20
            elif method == "MD":
                mds += 1
                mult = 1.12
            elif method == "Dec":
                decs += 1
            else:
                others += 1
                mult = 0.8
        else:
            losses += 1
            if method == "Fall":
                mult = 1.20
            elif method == "TF":
                mult = 1.15

        elo = round(elo + K * mult * (score - expected))
        elo_hist.append(elo)

    total = wins + losses
    bonus_wins = falls + tfs + mds
    win_pct = (wins / total * 100) if total else 50.0
    bonus_rate = (bonus_wins / wins * 100) if wins else 0.0
    pin_rate = (falls / wins * 100) if wins else 0.0

    last5 = matches[-5:]
    l5_wins = sum(1 for m in last5 if m.get("result") == "W")
    l5_rate = (l5_wins / len(last5) * 100) if last5 else 50.0

    return {
        "wins": wins,
        "losses": losses,
        "total": total,
        "falls": falls,
        "tfs": tfs,
        "mds": mds,
        "decs": decs,
        "others": others,
        "win_pct": win_pct,
        "bonus_rate": bonus_rate,
        "pin_rate": pin_rate,
        "elo": int(elo),
        "elo_hist": elo_hist,
        "l5_wins": l5_wins,
        "l5_count": len(last5),
        "l5_rate": l5_rate,
    }


def find_common_opponents(wA: Dict, wB: Dict) -> List[Dict]:
    map_b = {}
    for m in wB.get("matches", []):
        k = norm_name(m.get("opponent", ""))
        if k and k != norm_name(wA.get("name", "")):
            map_b[k] = m

    def pts(m: Dict) -> float:
        r, meth = m.get("result", "W"), m.get("method", "Dec")
        if r == "W":
            return {"Fall": 6.0, "TF": 5.0, "MD": 4.0, "Dec": 3.0}.get(meth, 2.5)
        return {"Dec": -1.0, "MD": -2.0, "TF": -3.0, "Fall": -4.0}.get(meth, -1.5)

    commons = []
    for mA in wA.get("matches", []):
        k = norm_name(mA.get("opponent", ""))
        if k in map_b:
            mB = map_b[k]
            commons.append({
                "opponent": mA.get("opponent", ""),
                "school": mA.get("oppSchool") or mB.get("oppSchool", ""),
                "resA": f"{mA.get('result')} {mA.get('method')} {mA.get('detail', '')}".strip(),
                "resB": f"{mB.get('result')} {mB.get('method')} {mB.get('detail', '')}".strip(),
                "diff": pts(mA) - pts(mB),
            })
    return commons


def predict_match(wA: Dict, wB: Dict, sA: Dict, sB: Dict, commons: List[Dict], weights: Dict) -> Dict:
    total_w = sum(weights[k] for k in ("elo", "bonus", "common", "sos", "form")) or 1
    elo_prob_a = (1.0 / (1.0 + math.pow(10, (sB["elo"] - sA["elo"]) / 280.0))) * 100 - 50
    bonus_edge = (sA["bonus_rate"] - sB["bonus_rate"]) * 0.45
    common_edge = 0.0
    if commons:
        avg_diff = sum(c["diff"] for c in commons) / len(commons)
        common_edge = max(-35.0, min(35.0, avg_diff * 8.0))
    sos_edge = (wA.get("sos", 65) - wB.get("sos", 65)) * 0.5 + (wB.get("rankTier", 4) - wA.get("rankTier", 4)) * 6
    form_edge = (sA["l5_rate"] - sB["l5_rate"]) * 0.45

    wt_step = (int(wA.get("weight", 126)) - int(wB.get("weight", 126))) / 6.0
    c_wt = wt_step * weights["wt_shift"]

    c_elo = elo_prob_a * (weights["elo"] / total_w) * 1.4
    c_bonus = bonus_edge * (weights["bonus"] / total_w) * 1.4
    c_common = common_edge * (weights["common"] / total_w) * 1.4
    c_sos = sos_edge * (weights["sos"] / total_w) * 1.4
    c_form = form_edge * (weights["form"] / total_w) * 1.4

    prob_a = max(4.0, min(96.0, 50.0 + c_elo + c_bonus + c_common + c_sos + c_form + c_wt))
    prob_b = 100.0 - prob_a
    fav_a = prob_a >= prob_b
    fav_prob = prob_a if fav_a else prob_b
    fav_bonus = sA["bonus_rate"] if fav_a else sB["bonus_rate"]

    outcome = "Decision (Close)"
    if fav_prob < 55:
        outcome = "Toss-Up / Overtime"
    elif fav_prob >= 82 and fav_bonus >= 60:
        outcome = "Fall or Tech Fall"
    elif fav_prob >= 72:
        outcome = "Major Decision"
    elif fav_prob >= 62:
        outcome = "Decision"

    return {
        "prob_a": prob_a,
        "prob_b": prob_b,
        "fav_name": wA["name"] if fav_a else wB["name"],
        "fav_prob": fav_prob,
        "outcome": outcome,
        "wt_step": wt_step,
        "factors": {
            "Elo Gap": c_elo,
            "Bonus Rate": c_bonus,
            "Common Opp.": c_common,
            "SoS / Rank": c_sos,
            "Recent Form": c_form,
            "Wt-Class Bump": c_wt,
        },
    }


# ---------------------------------------------------------------------------
# UI LAYOUT
# ---------------------------------------------------------------------------
wrestlers = load_wrestlers()

st.sidebar.title("🤼 NJ MatScout Pro")
st.sidebar.caption("Dynamic NJSIAA Scouting Engine (120 / 126 / 132 lbs)")

# Weight class filter
wt_filter = st.sidebar.multiselect(
    "Weight Classes to Include",
    options=[106, 113, 120, 126, 132, 138, 144, 150, 157, 165, 175, 190, 215, 285],
    default=TARGET_WEIGHTS,
)
filtered = [w for w in wrestlers if int(w.get("weight", 126)) in wt_filter] or wrestlers

st.sidebar.markdown("---")
st.sidebar.subheader("⚙️ Model Weights")
weights = {
    "elo": st.sidebar.slider("Elo Rating", 0, 60, 35),
    "bonus": st.sidebar.slider("Bonus-Point Rate", 0, 50, 20),
    "common": st.sidebar.slider("Common Opponents", 0, 50, 20),
    "sos": st.sidebar.slider("SoS / Rankings", 0, 40, 15),
    "form": st.sidebar.slider("Recent Form", 0, 40, 10),
    "wt_shift": st.sidebar.slider("Weight-Class Bump (% / step)", 0, 15, 6),
}
st.sidebar.info("📅 **NJSIAA Reminder:** Jan 1 = **+2 lb growth allowance**.")

# Header
st.title("NJ MatScout Pro — Head-to-Head Comparison & Prediction")
st.caption(f"Loaded **{len(filtered)}** NJ wrestler(s) across weight classes: {', '.join(map(str, sorted(wt_filter)))} lbs")

labels = [f"{w['name']} — {w['school']} ({w.get('grade','')}, {w['weight']} lbs)" for w in filtered]
idx_mason = next((i for i, w in enumerate(filtered) if "mason" in w["name"].lower()), 0)
idx_dustin = next((i for i, w in enumerate(filtered) if "dustin" in w["name"].lower()), min(1, len(filtered) - 1))

col1, col2 = st.columns(2)
with col1:
    sel_a = st.selectbox("🔵 Blue Corner (Wrestler A)", options=range(len(filtered)), index=idx_mason, format_func=lambda i: labels[i])
with col2:
    sel_b = st.selectbox("🔴 Red Corner (Wrestler B)", options=range(len(filtered)), index=idx_dustin, format_func=lambda i: labels[i])

wA, wB = filtered[sel_a], filtered[sel_b]
sA, sB = compute_stats(wA), compute_stats(wB)
commons = find_common_opponents(wA, wB)
pred = predict_match(wA, wB, sA, sB, commons, weights)

# Prediction Banner
st.markdown("---")
st.subheader(f"Projected Winner: **{pred['fav_name']}** ({pred['fav_prob']:.1f}%) — *{pred['outcome']}*")
m1, m2, m3, m4 = st.columns(4)
m1.metric(wA["name"], f"{pred['prob_a']:.1f}%", f"Elo {sA['elo']} ({sA['wins']}-{sA['losses']})")
m2.metric(wB["name"], f"{pred['prob_b']:.1f}%", f"Elo {sB['elo']} ({sB['wins']}-{sB['losses']})")
m3.metric("Bonus-Point Edge", f"{sA['bonus_rate'] - sB['bonus_rate']:+.0f}%", f"{sA['bonus_rate']:.0f}% vs {sB['bonus_rate']:.0f}%")
m4.metric("Common Opponents", str(len(commons)), "Transitive check")

st.progress(pred["prob_a"] / 100.0)

# Charts Row
c_left, c_right = st.columns(2)
with c_left:
    fig_elo = go.Figure()
    fig_elo.add_trace(go.Scatter(y=sA["elo_hist"], mode="lines+markers", name=wA["name"], line=dict(color="#3b82f6", width=3)))
    fig_elo.add_trace(go.Scatter(y=sB["elo_hist"], mode="lines+markers", name=wB["name"], line=dict(color="#ef4444", width=3)))
    fig_elo.update_layout(title="Elo Rating Trajectory", xaxis_title="Match #", yaxis_title="Elo", template="plotly_dark", height=320)
    st.plotly_chart(fig_elo, use_container_width=True)

with c_right:
    names = list(pred["factors"].keys())
    vals = list(pred["factors"].values())
    colors = ["#3b82f6" if v >= 0 else "#ef4444" for v in vals]
    fig_fac = go.Figure(go.Bar(x=vals, y=names, orientation="h", marker_color=colors))
    fig_fac.update_layout(title="Prediction Factor Breakdown (+ Blue / - Red)", template="plotly_dark", height=320)
    st.plotly_chart(fig_fac, use_container_width=True)

# Tabs for Details
tab_stats, tab_common, tab_all = st.tabs(["📊 Tale of the Tape & Logs", "🤝 Common Opponents", "🗺️ All NJ Wrestlers (120/126/132)"])

with tab_stats:
    tape = pd.DataFrame([
        {"Metric": "Record", wA["name"]: f"{sA['wins']}-{sA['losses']}", wB["name"]: f"{sB['wins']}-{sB['losses']}"},
        {"Metric": "Weight Class", wA["name"]: f"{wA['weight']} lbs", wB["name"]: f"{wB['weight']} lbs"},
        {"Metric": "Elo Rating", wA["name"]: sA["elo"], wB["name"]: sB["elo"]},
        {"Metric": "Bonus-Point Rate", wA["name"]: f"{sA['bonus_rate']:.1f}%", wB["name"]: f"{sB['bonus_rate']:.1f}%"},
        {"Metric": "Falls / TF / MD / Dec", wA["name"]: f"{sA['falls']}/{sA['tfs']}/{sA['mds']}/{sA['decs']}", wB["name"]: f"{sB['falls']}/{sB['tfs']}/{sB['mds']}/{sB['decs']}"},
        {"Metric": "Recent Form (L5)", wA["name"]: f"{sA['l5_wins']}-{sA['l5_count']-sA['l5_wins']}", wB["name"]: f"{sB['l5_wins']}-{sB['l5_count']-sB['l5_wins']}"},
    ])
    st.dataframe(tape, use_container_width=True, hide_index=True)

    lc1, lc2 = st.columns(2)
    with lc1:
        st.markdown(f"**{wA['name']} Match Log**")
        st.dataframe(pd.DataFrame(wA.get("matches", [])), use_container_width=True, hide_index=True)
    with lc2:
        st.markdown(f"**{wB['name']} Match Log**")
        st.dataframe(pd.DataFrame(wB.get("matches", [])), use_container_width=True, hide_index=True)

with tab_common:
    if commons:
        st.dataframe(pd.DataFrame(commons), use_container_width=True, hide_index=True)
    else:
        st.info("No common opponents logged yet between these two wrestlers.")

with tab_all:
    rows = []
    for w in filtered:
        s = compute_stats(w)
        rows.append({
            "Name": w["name"],
            "School": w["school"],
            "Conference": w.get("conference", ""),
            "Weight": w["weight"],
            "Grade": w.get("grade", ""),
            "Record": f"{s['wins']}-{s['losses']}",
            "Elo": s["elo"],
            "Bonus %": round(s["bonus_rate"], 1),
        })
    df_all = pd.DataFrame(rows).sort_values("Elo", ascending=False)
    st.dataframe(df_all, use_container_width=True, hide_index=True)