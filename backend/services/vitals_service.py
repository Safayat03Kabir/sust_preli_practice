# ---------------------------------------------------------
# backend/services/vitals_service.py
# ---------------------------------------------------------
# Pure-Python vitals anomaly detection.
#
# DESIGN GOALS:
#   - No LLM calls. Threshold logic must be deterministic,
#     auditable, and instant.
#   - Returns BOTH a human-readable list of anomalies AND a
#     numeric score modifier that the LLM service can fold
#     into its triage score.
#   - Thresholds are based on commonly cited adult ranges
#     (AHA / WHO). For pediatric or pregnancy-specific
#     adjustments, plug in a profile resolver here.
#
# PLUG-AND-PLAY HOOK:
#   When we add device integration (Bluetooth BP cuffs,
#   pulse oximeters), the raw payload transformer will
#   live in `services/devices_service.py` and feed this
#   module through the same `analyze_vitals()` entrypoint.
# ---------------------------------------------------------

from __future__ import annotations

from typing import Any, Optional


# ---------------------------------------------------------
# Threshold tables
# ---------------------------------------------------------
# Each entry: (low_warn, low_crit, high_warn, high_crit, label)
# ---------------------------------------------------------
_BP_RANGES = {
    # systolic / diastolic pairs evaluated together
    "systolic": (90, 80, 140, 180, "Systolic BP"),
    "diastolic": (60, 50, 90, 120, "Diastolic BP"),
}

_HEART_RATE = (50, 40, 100, 130, "Heart rate")
_TEMP_C = (35.5, 34.0, 37.7, 39.5, "Temperature")
_SPO2 = (95, 92, 100, 100, "SpO2")             # only low matters
_GLUCOSE = (70, 54, 140, 250, "Glucose")


def _eval_range(
    name: str,
    value: float,
    thresholds: tuple[float, float, float, float, str],
    flags: list[str],
    details: dict[str, Any],
) -> int:
    """
    Evaluate a single vital against its thresholds.

    Returns a per-vital severity score (0..3) that contributes
    to the overall `score_modifier`.
    """
    low_warn, low_crit, high_warn, high_crit, label = thresholds
    sev = 0
    if value < low_crit:
        flags.append(f"CRITICAL LOW {label}: {value}")
        sev = max(sev, 3)
    elif value < low_warn:
        flags.append(f"Low {label}: {value}")
        sev = max(sev, 2)
    elif value > high_crit:
        flags.append(f"CRITICAL HIGH {label}: {value}")
        sev = max(sev, 3)
    elif value > high_warn:
        flags.append(f"High {label}: {value}")
        sev = max(sev, 2)

    details[name] = {"value": value, "severity": sev}
    return sev


def _parse_bp(bp: Optional[str]) -> tuple[Optional[float], Optional[float]]:
    """Parse '120/80' -> (120.0, 80.0). Returns (None, None) on failure."""
    if not bp or "/" not in bp:
        return None, None
    try:
        sys, dia = bp.split("/", 1)
        return float(sys), float(dia)
    except ValueError:
        return None, None


# ---------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------
def analyze_vitals(
    blood_pressure: Optional[str] = None,
    heart_rate: Optional[float] = None,
    temp: Optional[float] = None,
    spo2: Optional[float] = None,
    glucose: Optional[float] = None,
) -> dict[str, Any]:
    """
    Inspect a vitals payload and return a structured analysis.

    Returns a dict shaped::

        {
            "anomalies":   [str, ...],   # human-readable
            "score_modifier": int,       # 0..6 added to base LLM score
            "details":     { ... }       # per-metric severity map
        }
    """
    flags: list[str] = []
    details: dict[str, Any] = {}
    score = 0

    # ---- Blood pressure ----
    sys, dia = _parse_bp(blood_pressure)
    if sys is not None:
        score = max(
            score,
            _eval_range("systolic_bp", sys, _BP_RANGES["systolic"], flags, details),
        )
    if dia is not None:
        score = max(
            score,
            _eval_range("diastolic_bp", dia, _BP_RANGES["diastolic"], flags, details),
        )

    # ---- Heart rate ----
    if heart_rate is not None:
        score = max(score, _eval_range("heart_rate", heart_rate, _HEART_RATE, flags, details))

    # ---- Temperature ----
    if temp is not None:
        score = max(score, _eval_range("temp_c", temp, _TEMP_C, flags, details))

    # ---- SpO2 (only low-end severity) ----
    if spo2 is not None:
        if spo2 < _SPO2[1]:
            flags.append(f"CRITICAL LOW SpO2: {spo2}%")
            details["spo2"] = {"value": spo2, "severity": 3}
            score = max(score, 3)
        elif spo2 < _SPO2[0]:
            flags.append(f"Low SpO2: {spo2}%")
            details["spo2"] = {"value": spo2, "severity": 2}
            score = max(score, 2)
        else:
            details["spo2"] = {"value": spo2, "severity": 0}

    # ---- Glucose ----
    if glucose is not None:
        score = max(score, _eval_range("glucose", glucose, _GLUCOSE, flags, details))

    return {
        "anomalies": flags,
        # Cap at 6 so the LLM base score (0..4) can land at most at 10.
        "score_modifier": min(score, 6),
        "details": details,
    }