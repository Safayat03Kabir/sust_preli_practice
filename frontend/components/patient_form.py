# ---------------------------------------------------------
# frontend/components/patient_form.py
# ---------------------------------------------------------
# Reusable patient picker + creator widget. Used in both
# the "New Intake" and "Patient History" tabs.
# ---------------------------------------------------------

from __future__ import annotations

import streamlit as st

from frontend.components.api_client import api_get, api_post


def render_patient_form(key_prefix: str = "patient") -> int | None:
    """
    Render a patient selector with an inline "create new"
    expander. Returns the selected patient_id (int) or None.

    `key_prefix` keeps the widget keys unique across tabs
    so Streamlit's session state doesn't cross-contaminate.
    """
    st.subheader("Patient")

    # ---- Lazy-load the patient list ----
    try:
        patients = api_get("/patients/", limit=200)
    except Exception as exc:
        st.error(f"Could not load patients: {exc}")
        patients = []

    labels = [
        f"#{p['id']} · {p['name']} ({p['age']}/{p['gender'][0].upper()})"
        for p in patients
    ]
    options = [None] + patients
    display = ["— Select an existing patient —"] + labels

    idx = st.selectbox(
        "Existing patients",
        range(len(options)),
        format_func=lambda i: display[i],
        key=f"{key_prefix}_select",
    )
    selected = options[idx]

    # ---- Create new patient ----
    with st.expander("➕ Create a new patient"):
        with st.form(f"{key_prefix}_new_patient", clear_on_submit=True):
            c1, c2 = st.columns(2)
            name = c1.text_input("Full name *")
            age = c2.number_input("Age *", min_value=0, max_value=130, step=1, value=30)
            c3, c4 = st.columns(2)
            gender = c3.selectbox("Gender *", ["male", "female", "other"])
            contact = c4.text_input("Contact (optional)")
            submitted = st.form_submit_button("Create")

            if submitted:
                if not name.strip():
                    st.warning("Name is required.")
                else:
                    try:
                        new = api_post(
                            "/patients/",
                            {
                                "name": name.strip(),
                                "age": int(age),
                                "gender": gender,
                                "contact": contact.strip() or None,
                            },
                        )
                        st.success(f"Created patient #{new['id']} — {new['name']}")
                        st.session_state[f"{key_prefix}_new_id"] = new["id"]
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Failed to create patient: {exc}")

    # Honor a freshly-created patient id from this session
    if (created := st.session_state.get(f"{key_prefix}_new_id")) and selected is None:
        return int(created)

    return selected["id"] if selected else None