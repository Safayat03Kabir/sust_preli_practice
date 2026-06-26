# ---------------------------------------------------------
# backend/services/__init__.py
# ---------------------------------------------------------
# Service-layer namespace. Each module exposes a cohesive
# capability (translation, vitals analysis, LLM triage) and
# nothing else. Routers depend on these — never on each other.
# ---------------------------------------------------------
