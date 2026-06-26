# ---------------------------------------------------------
# frontend/components/triage_panel.py
# ---------------------------------------------------------
# Renders the structured Triage Report returned by the
# backend. Color-codes the urgency score so the clinician
# can triage at a glance.
# ---------------------------------------------------------

from __future__ import annotations

import streamlit as st


_URGENCY_COLORS = {
    "self_care":            "#2ecc71",  # green
    "clinic_within_24h":    "#f1c40f",  # yellow
    "clinic_within_4h":     "#e67e22",  # orange
    "emergency":            "#e74c3c",  # red
    "emergency_ambulance":  "#8e44ad",  # purple
}


_URGENCY_LABELS = {
    "self_care":            "Self-care / routine",
    "clinic_within_24h":    "Clinic within 24 hours",
    "clinic_within_4h":     "Clinic within 4 hours",
    "emergency":            "Emergency department",
    "emergency_ambulance":  "Emergency — call ambulance",
}


def _score_color(score: int) -> str:
    if score <= 2:
        return "#2ecc71"
    if score <= 5:
        return "#f1c40f"
    if score <= 7:
        return "#e67e22"
    return "#e74c3c"


def render_triage_panel(report: dict) -> None:
    """Render a TriageReport dict from the API."""
    score = report.get("triage_score", 0)
    urgency = report.get("referral_urgency", "self_care")
    color = _score_color(score)
    label = _URGENCY_LABELS.get(urgency, urgency)

    # ---- Headline metrics ----
    m1, m2 = st.columns([1, 2])
    m1.markdown(
        f"""
        <div style="border:2px solid {color}; border-radius:12px; padding:18px; text-align:center;">
            <div style="font-size:14px; color:#555;">TRIAGE SCORE</div>
            <div style="font-size:56px; font-weight:700; color:{color};">{score}</div>
            <div style="font-size:12px; color:#777;">out of 10</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    m2.markdown(
        f"""
        <div style="border:2px solid {color}; border-radius:12px; padding:18px;">
            <div style="font-size:14px; color:#555;">REFERRAL URGENCY</div>
            <div style="font-size:24px; font-weight:700; color:{color};">{label}</div>
            <div style="font-size:12px; color:#777;">key: {urgency}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ---- Reasoning ----
    st.subheader("AI Reasoning")
    st.write(report.get("ai_reasoning") or report.get("reasoning") or "—")

    # ---- Differential ----
    st.subheader("Differential Diagnosis")
    diff = report.get("differential") or []
    if diff:
        for item in diff:
            st.markdown(f"- {item}")
    else:
        st.info("No differential provided.")

    # ---- First-aid / Suggested actions ----
    st.subheader("First-Aid / Suggested Actions")
    actions = report.get("suggested_actions") or report.get("first_aid") or []
    if actions:
        for action in actions:
            st.markdown(f"- {action}")
    else:
        st.info("No first-aid steps returned.")

    # ---- Vitals flags (audit) ----
    flags = report.get("vitals_flags") or {}
    if flags.get("anomalies"):
        with st.expander("Vitals anomaly flags"):
            for a in flags["anomalies"]:
                st.markdown(f"- {a}")
            st.caption(f"Score modifier: +{flags.get('score_modifier', 0)}")