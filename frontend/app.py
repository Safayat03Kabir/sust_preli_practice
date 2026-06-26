# ---------------------------------------------------------
# frontend/app.py
# ---------------------------------------------------------
# Streamlit entry point. Two tabs in Phase 1:
#
#   Tab 1 — New Intake
#       pick/create patient → type symptoms (BN or EN)
#       → enter vitals → Generate Triage Report
#
#   Tab 2 — Patient History
#       search patient → view historical vitals +
#       triage reports in tables
#
# Run locally:
#     streamlit run frontend/app.py
# ---------------------------------------------------------

from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from frontend.components.api_client import api_get, api_post
from frontend.components.patient_form import render_patient_form
from frontend.components.triage_panel import render_triage_panel

# ---------------------------------------------------------
# Page config — must be the first Streamlit call.
# ---------------------------------------------------------
st.set_page_config(
    page_title="Rural Healthcare Triage",
    page_icon="🩺",
    layout="wide",
)

st.title("🩺 AI-Powered Rural Healthcare Triage Assistant")
st.caption("Phase 1 MVP · text-only intake · plug-and-play LLM")

# Backend URL is read from .env (loaded by python-dotenv via `streamlit run`)
api_base = os.getenv("API_BASE_URL", "http://localhost:8000")
with st.sidebar:
    st.markdown("### Backend")
    st.code(api_base, language="bash")
    try:
        h = api_get("/health")
        st.success(f"Online · v{h.get('version','?')}")
    except Exception as exc:
        st.error(f"Offline: {exc}")


# ---------------------------------------------------------
# Tab layout
# ---------------------------------------------------------
tab_intake, tab_history = st.tabs(["📝 New Intake", "📚 Patient History"])


# =========================================================
# TAB 1 — New Intake
# =========================================================
with tab_intake:
    patient_id = render_patient_form(key_prefix="intake")

    if patient_id is None:
        st.info("Select or create a patient to begin an intake.")
        st.stop()

    # ---- Patient details preview ----
    try:
        patient = api_get(f"/patients/{patient_id}")
        st.markdown(
            f"**Patient:** {patient['name']} · "
            f"{patient['age']} y/o {patient['gender']} · "
            f"contact: {patient.get('contact') or '—'}"
        )
    except Exception:
        pass

    # ---- Symptoms ----
    st.subheader("Symptoms")
    symptoms = st.text_area(
        "Describe the patient's symptoms (Bengali or English)",
        height=120,
        placeholder="e.g. জ্বর, কাশি, শ্বাসকষ্ট  /  fever, cough, shortness of breath",
        key="intake_symptoms",
    )

    # ---- Vitals ----
    st.subheader("Vitals")
    c1, c2, c3 = st.columns(3)
    bp = c1.text_input("Blood pressure (sys/dia)", placeholder="120/80", key="intake_bp")
    hr = c2.number_input("Heart rate (bpm)", min_value=0.0, max_value=250.0, step=1.0, key="intake_hr")
    temp = c3.number_input("Temperature (°C)", min_value=25.0, max_value=45.0, step=0.1, key="intake_temp")
    c4, c5, _ = st.columns(3)
    spo2 = c4.number_input("SpO₂ (%)", min_value=0.0, max_value=100.0, step=1.0, key="intake_spo2")
    glucose = c5.number_input("Glucose (mg/dL)", min_value=0.0, max_value=1000.0, step=1.0, key="intake_glu")

    # ---- Live vitals preview ----
    with st.expander("Preview vitals anomalies (live)", expanded=False):
        try:
            preview = api_post(
                "/triage/check-vitals",
                {
                    "blood_pressure": bp or None,
                    "heart_rate": hr or None,
                    "temp": temp or None,
                    "spo2": spo2 or None,
                    "glucose": glucose or None,
                },
            )
            if preview["anomalies"]:
                for a in preview["anomalies"]:
                    st.warning(a)
                st.caption(f"Predicted score modifier: +{preview['score_modifier']}")
            else:
                st.success("No anomalies flagged by threshold rules.")
        except Exception as exc:
            st.caption(f"Live preview unavailable: {exc}")

    # ---- Submit ----
    if st.button("🚀 Generate Triage Report", type="primary", use_container_width=True):
        if not symptoms.strip():
            st.error("Please describe the symptoms before generating a report.")
            st.stop()

        with st.spinner("Running vitals analysis and LLM triage…"):
            try:
                report = api_post(
                    "/triage/",
                    {
                        "patient_id": patient_id,
                        "symptoms_text": symptoms.strip(),
                        "vitals": {
                            "blood_pressure": bp or None,
                            "heart_rate": hr or None,
                            "temp": temp or None,
                            "spo2": spo2 or None,
                            "glucose": glucose or None,
                        },
                    },
                )
            except Exception as exc:
                st.error(f"Triage request failed: {exc}")
                st.stop()

        st.divider()
        st.subheader("Triage Result")
        render_triage_panel(report)
        st.balloons()


# =========================================================
# TAB 2 — Patient History
# =========================================================
with tab_history:
    patient_id = render_patient_form(key_prefix="history")

    if patient_id is None:
        st.info("Select a patient to view their history.")
        st.stop()

    try:
        patient = api_get(f"/patients/{patient_id}")
    except Exception as exc:
        st.error(f"Could not load patient: {exc}")
        st.stop()

    st.markdown(
        f"**{patient['name']}** · {patient['age']} y/o {patient['gender']} · "
        f"contact: {patient.get('contact') or '—'}"
    )

    col_a, col_b = st.columns(2)

    # ---- Vitals history ----
    with col_a:
        st.subheader("Vitals")
        vitals_df = pd.DataFrame(patient.get("vitals") or [])
        if vitals_df.empty:
            st.info("No vitals recorded yet.")
        else:
            st.dataframe(
                vitals_df[["timestamp", "blood_pressure", "heart_rate", "temp", "spo2", "glucose"]],
                use_container_width=True,
                hide_index=True,
            )

    # ---- Triage history ----
    with col_b:
        st.subheader("Triage Reports")
        try:
            reports = api_get(f"/triage/patient/{patient_id}")
        except Exception as exc:
            st.error(f"Could not load reports: {exc}")
            reports = []

        if not reports:
            st.info("No triage reports yet.")
        else:
            summary_df = pd.DataFrame([
                {
                    "When": r["timestamp"],
                    "Score": r["triage_score"],
                    "Urgency": r["referral_urgency"],
                    "Symptoms (snippet)": (r["symptoms_text"][:60] + "…")
                    if len(r["symptoms_text"]) > 60 else r["symptoms_text"],
                }
                for r in reports
            ])
            st.dataframe(summary_df, use_container_width=True, hide_index=True)

            choice = st.selectbox(
                "Inspect a report",
                options=reports,
                format_func=lambda r: (
                    f"#{r['id']} · {r['timestamp']} · "
                    f"score {r['triage_score']} · {r['referral_urgency']}"
                ),
                index=0,
            )
            if choice:
                st.divider()
                render_triage_panel(choice)