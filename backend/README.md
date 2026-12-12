# The Logic Detective — Backend

Automated Digital Circuit Verification System (100% software-based combinational logic verification backend).

## Tech Stack
- **Web Framework:** FastAPI + Uvicorn
- **Database & Migrations:** PostgreSQL + SQLAlchemy 2.0 + Alembic
- **Validation & Settings:** Pydantic v2 + pydantic-settings
- **Authentication:** JWT (`PyJWT`) + `bcrypt`
- **Symbolic Logic & SAT:** SymPy
- **Vectorized Simulation:** NumPy
- **PDF Reports:** ReportLab
- **Testing:** Pytest + HTTPX

## Project Structure
```text
backend/
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py
├── app/
│   ├── api/v1/
│   │   ├── analysis.py       # Simplification, timing, analytics
│   │   ├── auth.py           # Register, login, token, refresh, me
│   │   ├── circuits.py       # Validation & Circuit CRUD
│   │   ├── faults.py         # ATPG, vector compaction, fault simulation
│   │   ├── reports.py        # ReportLab PDF generation & listing
│   │   ├── router.py
│   │   └── simulation.py     # Simulation, truth tables, verification, equivalence
│   ├── core/
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   └── security.py
│   ├── db/
│   │   ├── base.py
│   │   └── session.py
│   ├── engine/
│   │   ├── fault_simulator.py
│   │   ├── simplifier.py
│   │   ├── simulator.py
│   │   ├── sympy_utils.py
│   │   ├── test_generator.py
│   │   ├── timing.py
│   │   └── validator.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── main.py
├── tests/
├── .env.example
├── alembic.ini
├── pytest.ini
└── requirements.txt
```

## Setup Instructions

1. **Create & activate a virtual environment**
   ```bash
   cd backend
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Edit .env with your PostgreSQL credentials and a strong JWT_SECRET_KEY
   ```

4. **Create PostgreSQL database & run Alembic migrations**
   ```bash
   createdb logic_detective
   alembic upgrade head
   ```

5. **Run the FastAPI server**
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
   - Swagger UI: `http://localhost:8000/docs`
   - ReDoc: `http://localhost:8000/redoc`
   - OpenAPI Schema: `http://localhost:8000/openapi.json`

6. **Run Unit & Integration Tests**
   ```bash
   pytest -v
   ```
