# The Logic Detective — Automated Digital Circuit Verification System

A 100% software-based, full-stack digital combinational circuit design, simulation, formal verification, fault-analysis, and reporting platform built with **React, TypeScript, Vite, Tailwind CSS, React Flow, Recharts, FastAPI, PostgreSQL, SQLAlchemy, Alembic, SymPy, NumPy, and ReportLab**.

---

## Architecture Overview

```text
.
├── .env.example                 # Root environment variables for Docker Compose
├── docker-compose.yml           # PostgreSQL 16 + FastAPI + Nginx/React stack
├── README.md
├── backend/
│   ├── Dockerfile
│   ├── entrypoint.sh            # Waits for PostgreSQL, runs Alembic migrations, launches Uvicorn
│   ├── .env.example
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── alembic/                 # PostgreSQL schema migrations
│   ├── app/
│   │   ├── api/v1/              # REST endpoints (auth, circuits, simulation, faults, analysis, reports)
│   │   ├── core/                # Settings, JWT/bcrypt security, exception handlers
│   │   ├── db/                  # SQLAlchemy 2.0 engine & session management
│   │   ├── engine/              # Validator, NumPy simulator, SymPy simplifier/SAT, ATPG, timing
│   │   ├── models/              # PostgreSQL ORM models (users, circuits, runs, fault_simulations, reports)
│   │   ├── schemas/             # Pydantic v2 contracts
│   │   ├── services/            # Circuit CRUD, analytics aggregation, ReportLab PDF generation
│   │   └── main.py
│   └── tests/                   # Pytest unit, integration, and persistence tests
└── frontend/
    ├── Dockerfile               # Multi-stage Vite build -> Nginx SPA + /api reverse proxy
    ├── nginx.conf
    ├── .env.example
    ├── package.json
    └── src/
        ├── api/                 # Axios client with JWT bearer + refresh interceptor
        ├── components/
        │   ├── common/          # AppShell, ProtectedRoute, AlertBanner, MetricCard
        │   ├── designer/        # React Flow drag-and-drop gate palette & interactive canvas
        │   └── workbench/       # Live simulation, truth table, verify, faults/ATPG, optimize, timing
        ├── context/             # AuthContext
        ├── pages/               # Landing, Login, Register, Dashboard, Designer, Analytics, History, Profile
        ├── types/               # TypeScript API types
        └── utils/               # React Flow <-> CircuitDefinition JSON converter
```

---

## Option 1: Docker Compose Deployment (Recommended)

Runs **PostgreSQL 16**, **FastAPI** (auto-migrating via Alembic on startup), and **Nginx + React** together:

1. **Create root `.env` from template**

   ```bash
   cp .env.example .env
   # Update POSTGRES_PASSWORD and JWT_SECRET_KEY for production
   ```

2. **Build and start all services**

   ```bash
   docker compose up --build -d
   ```

3. **Verify running services**

   ```bash
   docker compose ps
   curl http://localhost/health
   ```

   - **Frontend Application:** `http://localhost`
   - **Backend Swagger UI:** `http://localhost/docs` (or `http://localhost:8000/docs`)
   - **PostgreSQL:** `localhost:5432`

4. **Stop or reset**

   ```bash
   docker compose down          # stop containers (keeps PostgreSQL volume)
   docker compose down -v       # stop and wipe database volume
   ```

---

## Option 2: Clean Local Installation (Without Docker)

### Prerequisites

- Python 3.9+ (3.11 recommended)
- Node.js 18+ and npm
- PostgreSQL 14+

### 1. Database Setup

```bash
createdb logic_detective
```

### 2. Backend Setup & Run

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env
# Edit .env if your PostgreSQL user/password/host differs:
# DATABASE_URL="postgresql+psycopg://postgres:postgres@localhost:5432/logic_detective"

alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Swagger UI: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`

### 3. Frontend Setup & Run

```bash
cd frontend
cp .env.example .env
# Ensure VITE_API_BASE_URL=http://localhost:8000/api/v1

npm install
npm run dev
```

- Open `http://localhost:5173`

### 4. Production Build Check (Frontend)

```bash
cd frontend
npm run build
```

### 5. Combined Local Dev Launcher (Starts Backend + Frontend Together)

```bash
chmod +x scripts/start_dev.sh
./scripts/start_dev.sh
```

- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- Swagger Docs: `http://localhost:8000/docs`

---

## Running Backend Automated Tests

```bash
cd backend
source .venv/bin/activate
pytest -v
```

Tests cover:

- User registration, duplicate prevention, JSON & OAuth2 login, token refresh, `/auth/me`, and unauthorized access handling
- Circuit JSON schema validation, cycle detection, arity checks, undefined nets, CRUD, and cross-user isolation
- All 7 gate types (`AND`, `OR`, `NOT`, `NAND`, `NOR`, `XOR`, `XNOR`), truth-table generation, and automated verification
- SymPy DNF/CNF Boolean optimization, netlist synthesis, and formal SAT equivalence checking
- SAT-based ATPG test-vector generation, greedy set-cover reduction, and `SA0`/`SA1`/`GATE_MUTATION`/`BRIDGING_AND`/`BRIDGING_OR` fault simulation
- Critical-path timing analysis, analytics aggregation, verification history, ReportLab PDF downloads, and database persistence across sessions

---

## AI Assistant Configuration

### Creating and Configuring API Credentials Safely

Never place API keys in frontend code, `VITE_*` variables, logs, or committed `.env` files (`.env` files are excluded in `.gitignore`). Keep all credentials strictly in `backend/.env` (local) or your deployment secret manager / root `.env` (Docker Compose).

- **Google Gemini AI Assistant (`LLM_PROVIDER=gemini`)**
  - Create an API key in Google AI Studio and set `LLM_PROVIDER=gemini`, `LLM_MODEL=gemini-3.5-flash-lite` (or another supported Interactions model), and `GEMINI_API_KEY` in `backend/.env` or Docker `.env`.
  - `POST /api/v1/assistant/chat` validates non-empty messages (`<= ASSISTANT_MAX_MESSAGE_CHARS`), enforces `LLM_TIMEOUT_SECONDS`, and sanitizes provider errors so keys or internal stack details never reach clients.

---

## Production Deployment Checklist

- **GitHub Pages (Frontend Static Website):**
  - `.github/workflows/deploy-pages.yml` builds and publishes `frontend/dist` for GitHub Pages (`VITE_BASE_PATH=/Hackverse/`, SPA `404.html` fallback).
  - In GitHub repository **Settings → Pages**, set **Source** to **GitHub Actions**.
  - Because GitHub Pages hosts static frontend files only and cannot run Python/FastAPI, PostgreSQL, or hold private backend API keys, deploy the `backend/` Docker service separately (e.g., Render, Railway, Fly.io, Cloud Run, or a VPS) with `CORS_ORIGINS` including your `https://<username>.github.io` origin.
  - Then add Repository Variable `VITE_API_BASE_URL` (e.g., `https://your-backend-host.example.com/api/v1`) in **Settings → Secrets and variables → Actions → Variables** and re-run the **Deploy Frontend to GitHub Pages** workflow.
- **Secrets:** Set a cryptographically random `JWT_SECRET_KEY` (at least 32 characters), `POSTGRES_PASSWORD`, and `GEMINI_API_KEY` via your secret manager or untracked `.env`.
- **Database:** Use managed PostgreSQL (RDS, Cloud SQL, Supabase, etc.) or persistent volume backups, and run `alembic upgrade head` on release.
- **TLS / Reverse Proxy:** Terminate HTTPS in front of Nginx/load balancer and restrict `CORS_ORIGINS` in `backend/.env` to your deployed frontend origin(s).
- **Workers:** In production without `--reload`, run `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4`.
