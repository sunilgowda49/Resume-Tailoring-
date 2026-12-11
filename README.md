# TailorCV — AI Resume Tailoring Studio

**TailorCV Studio** is a production-grade, full-stack AI resume tailoring workbench built on a 100% free, pluggable tech stack, with web deployment (Vercel + Render / Hugging Face Spaces + Supabase) and an installable Android APK build via Capacitor.

## Core Features

- **Real PDF & DOCX Parsing (`backend/services/parser.py`)**: Extracts text from uploaded `.pdf` (PyMuPDF primary with `pdfplumber` multi-column/table fallback) and `.docx` (`python-docx`) files into a strict Pydantic v2 `ResumeSchema`.
- **Multi-Provider LLM Engine (`backend/services/llm_provider.py`)**: Pluggable provider interface supporting **Google Gemini** (`gemini-3.5-flash-lite`), **Groq** (`openai/gpt-oss-120b`), **OpenRouter** (`google/gemma-4-31b-it:free`), and local **Ollama** (`http://localhost:11434`), with strict JSON schema validation, repair retries, and automatic model fallback.
- **Hybrid ATS Matching (`backend/services/matcher.py`)**: Computes a 0-100% ATS Match Score combining synonym-normalized keyword coverage (50%) and dense semantic similarity (50%) using local `sentence-transformers/all-MiniLM-L6-v2` or Gemini Embeddings API (`gemini-embedding-001`).
- **Interactive Missing JD Skills Insertion**: Click `+` on any missing JD skill pill (or batch-select / **Add All**) to insert categorized skills directly into `TECHNICAL SKILLS`, update the live preview, and recalculate ATS scores in real time.
- **AI Diff Viewer & Anti-Hallucination Guardrails (`backend/services/tailor.py`)**: Word-level red/green diff cards with programmatic source-grounding audits (`verified` vs. `warning` with exact `flagged_terms`), plus per-bullet Accept, Reject, Inline Edit, and Accept All controls.
- **1-Page ATS Preview & Export (`backend/services/exporter.py`)**: Print-accurate US Letter 1-page preview with overflow alerts, universal ASCII punctuation sanitization (no black missing-glyph boxes in PDFs), adaptive 1-page auto-fit PDF export (Typst / WeasyPrint / ReportLab), and `.docx` export.
- **Master Profile Vault & Version History**: Persistent storage in **Supabase PostgreSQL** (`DATABASE_URL`) or automatic local **SQLite (`tailorcv.db`)** fallback.
- **Authentication & API Key Management**: Optional **Supabase Auth** (Sign In, Sign Up, Password Reset, Email Confirmation Resend) plus runtime API key overrides in the Settings drawer (stored only in browser `localStorage`).

## Local Setup

### 1. Environment Variables
Copy the example env files and add your free-tier keys (never commit `.env` or `.env.local`):

```powershell
copy backend\.env.example backend\.env
copy frontend\.env.example frontend\.env.local
```

See [`.env.example`](.env.example), [`backend/.env.example`](backend/.env.example), and [`frontend/.env.example`](frontend/.env.example) for all options.

### 2. Backend (`http://localhost:8000`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Run backend tests:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 3. Frontend (`http://localhost:3000`)
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

## Free-Tier Cloud Deployment

1. **Supabase**: Create a free Postgres project, copy your Postgres connection string into `DATABASE_URL` and optional Auth keys (`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_JWT_SECRET`).
2. **Backend (Render or Hugging Face Spaces)**: Deploy `backend/` using `backend/Dockerfile` or `render.yaml`. Set `EMBEDDING_PROVIDER=gemini` on 512 MB free-tier hosts to keep memory footprint low.
3. **Frontend (Vercel)**: Deploy `frontend/` and configure `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`.

## Android APK Build (Capacitor)

1. Set `NEXT_PUBLIC_API_URL` (e.g. your deployed Render/HF URL, or configure it dynamically inside the app's **Settings -> Backend API URL** drawer using `http://10.0.2.2:8000` for Android Emulator or your LAN IP).
2. Build the static bundle, sync Android, and compile the debug APK:
   ```powershell
   cd frontend
   npm run build:mobile
   npx cap sync android
   cd android
   .\gradlew assembleDebug
   ```
3. Output APK path: `frontend/android/app/build/outputs/apk/debug/app-debug.apk`.
