System Role: You are an expert Full-Stack AI Engineer and Software Architect. Your task is to build Phase 1 (the MVP) of an "AI-Powered Rural Healthcare Triage Assistant."

Core Constraints & Architecture Philosophy:

Modularity is Paramount: The system must be designed using strict separation of concerns (Controllers/Routers, Services, Data Access). We are starting with text-only inputs, but the architecture must be plug-and-play so we can easily add Voice (STT), OCR, and TTS modules later without rewriting the core.

Tech Stack: FastAPI (Backend), Streamlit (Frontend), PostgreSQL (Database).

Zero-Cost APIs: Strictly use free-tier APIs. Use Groq API (Llama-3) OR Google Gemini API (Google AI Studio) for the LLM engine.

Phase 1 Scope (Current Focus):

Patient Management: Create/Retrieve patients via PostgreSQL.

Text-Based Intake: Manual text entry for symptoms (Bengali or English). Note: The translation step to English should be handled in a modular service so we can swap it out later.

Vitals Anomaly Detection: Pure Python statistical module evaluating standard medical thresholds.

LLM Triage: Feed translated text and vitals into the LLM to generate a structured JSON Triage Report (Score, Reasoning, Differential Diagnosis, First-Aid, Referral Urgency).

Step-by-Step Implementation Plan:

Step 1: Modular Directory Structure
Create the following workspace to enforce modularity:

Plaintext
/project_root
  .env                  
  docker-compose.yml    # PostgreSQL database
  /backend
    main.py             # App entry point, includes routers
    database.py         # SQLAlchemy setup
    models.py           # DB Models (Patient, Vitals, TriageReport)
    schemas.py          # Pydantic schemas validation
    /routers
      patients.py       # Patient CRUD routes
      intake.py         # Text intake route (Placeholder for future Voice/OCR)
      triage.py         # Vitals analysis and LLM Triage routes
    /services
      llm_service.py    # Groq/Gemini API integration
      vitals_service.py # Anomaly detection logic
      translation_service.py # deep-translator logic (BN to EN)
    requirements.txt
  /frontend
    app.py
    /components         # Modular UI components (e.g., patient_form.py)
    requirements.txt
Step 2: Database & Models
Design the PostgreSQL schema using SQLAlchemy (models.py):

Patients: id, name, age, gender, contact, created_at.

Vitals: id, patient_id, blood_pressure, heart_rate, temp, spo2, glucose, timestamp.

TriageReports: id, patient_id, symptoms_text, triage_score, ai_reasoning, suggested_actions, timestamp.

Step 3: FastAPI Backend Implementation

Implement services/vitals_service.py to flag anomalies based on standard thresholds.

Implement services/llm_service.py with a highly specific system prompt enforcing strict JSON output for the triage results.

Use FastAPI APIRouter in the /routers folder to expose these endpoints cleanly, then include them in main.py.

Step 4: Streamlit Frontend (app.py)
Build a clean, multi-tab UI that consumes the modular FastAPI endpoints:

Tab 1: New Intake (Phase 1):

Select or Create Patient.

Text area for Symptoms (supports Bengali/English text).

Number inputs for Vitals.

"Generate Triage Report" button.

Display the Triage Score (using color-coded metrics) and structured recommendations.

Tab 2: Patient History:

Search patient.

View historical data tables (vitals and past triage scores).

Please generate the complete codebase for this Phase 1 MVP. Start with the docker-compose.yml, followed by the requirements.txt files, and then build out the FastAPI backend starting with database.py, models.py, and the services/ layer. Ensure your code is heavily commented to indicate where future Voice/OCR/TTS integrations will be injected.