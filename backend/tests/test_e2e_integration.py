from __future__ import annotations

from pathlib import Path
from typing import Dict, Generator

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from alembic.config import Config
from app.db.session import get_db
from app.main import app


def test_alembic_migrations_and_database_persistence_across_restarts(
    tmp_path: Path,
) -> None:
    """Verify Alembic migrations, full E2E workflow, and persistence across fresh DB sessions."""
    db_file = tmp_path / "persisted_logic.db"
    db_url = f"sqlite:///{db_file}"

    # 1. Run Alembic migrations from clean empty DB
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.attributes["sqlalchemy.url"] = db_url
    command.upgrade(alembic_cfg, "head")

    # 2. First application session: register, create circuit, run all features
    engine_1 = create_engine(db_url, connect_args={"check_same_thread": False})
    Session1 = sessionmaker(autocommit=False, autoflush=False, bind=engine_1)

    def _get_db_1() -> Generator[Session, None, None]:
        db = Session1()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db_1
    try:
        with TestClient(app) as client1:
            reg = client1.post(
                "/api/v1/auth/register",
                json={
                    "email": "persist@example.com",
                    "username": "persist_user",
                    "password": "StrongPassword123!",
                    "full_name": "Persistence Tester",
                },
            )
            assert reg.status_code == 201
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            # Redundant 2-input multiplexer-like circuit: Y = (S & B) | (~S & A) | (A & B)
            mux_circuit = {
                "inputs": ["S", "A", "B"],
                "outputs": ["Y"],
                "gates": [
                    {"id": "G1", "type": "NOT", "inputs": ["S"], "output": "nS"},
                    {"id": "G2", "type": "AND", "inputs": ["S", "B"], "output": "t1"},
                    {"id": "G3", "type": "AND", "inputs": ["nS", "A"], "output": "t2"},
                    {"id": "G4", "type": "AND", "inputs": ["A", "B"], "output": "t3"},
                    {"id": "G5", "type": "OR", "inputs": ["t1", "t2", "t3"], "output": "Y"},
                ],
            }
            created = client1.post(
                "/api/v1/circuits",
                json={
                    "name": "2-to-1 MUX (Redundant)",
                    "description": "Persisted MUX circuit",
                    "circuit_json": mux_circuit,
                },
                headers=headers,
            )
            assert created.status_code == 201
            cid = created.json()["id"]

            # Simplify & prove synthesized netlist is valid and equivalent to original
            simp = client1.post(
                f"/api/v1/circuits/{cid}/simplify",
                json={"form": "dnf", "synthesize_netlist": True},
                headers=headers,
            )
            assert simp.status_code == 200
            synthesized = simp.json()["simplified_circuit_json"]
            val_synth = client1.post(
                "/api/v1/circuits/validate",
                json=synthesized,
                headers=headers,
            )
            assert val_synth.status_code == 200
            assert val_synth.json()["is_valid"] is True

            eq = client1.post(
                f"/api/v1/circuits/{cid}/equivalence",
                json={"target_circuit_json": synthesized},
                headers=headers,
            )
            assert eq.status_code == 200
            assert eq.json()["equivalent"] is True

            # Run fault simulation (note: consensus term A&B creates an undetectable redundant fault!)
            fs = client1.post(
                f"/api/v1/circuits/{cid}/fault-simulation",
                json={
                    "fault_models": ["SA0", "SA1", "GATE_MUTATION", "BRIDGING_OR"],
                },
                headers=headers,
            )
            assert fs.status_code == 200
            assert fs.json()["total_faults"] > 0

            # Generate PDF report & verify CORS-exposed headers
            pdf = client1.post(
                f"/api/v1/circuits/{cid}/report/pdf",
                json={"title": "MUX Persistence Report"},
                headers=headers,
            )
            assert pdf.status_code == 200
            assert pdf.content.startswith(b"%PDF-")
            assert "X-Report-Id" in pdf.headers
            assert "attachment; filename=" in pdf.headers["content-disposition"]
    finally:
        app.dependency_overrides.clear()
        engine_1.dispose()

    # 3. Simulate full server restart with a brand new SQLAlchemy engine & session
    engine_2 = create_engine(db_url, connect_args={"check_same_thread": False})
    Session2 = sessionmaker(autocommit=False, autoflush=False, bind=engine_2)

    def _get_db_2() -> Generator[Session, None, None]:
        db = Session2()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db_2
    try:
        with TestClient(app) as client2:
            login = client2.post(
                "/api/v1/auth/login",
                json={
                    "username_or_email": "persist_user",
                    "password": "StrongPassword123!",
                },
            )
            assert login.status_code == 200
            headers2 = {"Authorization": f"Bearer {login.json()['access_token']}"}

            circuits = client2.get("/api/v1/circuits", headers=headers2)
            assert circuits.status_code == 200
            assert circuits.json()["total"] == 1
            persisted_cid = circuits.json()["items"][0]["id"]

            runs = client2.get(
                f"/api/v1/runs?circuit_id={persisted_cid}", headers=headers2
            )
            assert runs.status_code == 200
            assert runs.json()["total"] >= 3

            fsims = client2.get(
                f"/api/v1/circuits/{persisted_cid}/fault-simulations",
                headers=headers2,
            )
            assert fsims.status_code == 200
            assert fsims.json()["total"] == 1

            reports = client2.get("/api/v1/reports", headers=headers2)
            assert reports.status_code == 200
            assert reports.json()["total"] == 1
    finally:
        app.dependency_overrides.clear()
        engine_2.dispose()


def test_negative_inputs_cors_and_error_handling(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verify 401/404/422/400 error paths and CORS preflight headers."""
    # 1. Unauthenticated request rejected
    unauth = client.get("/api/v1/circuits")
    assert unauth.status_code == 401

    # 2. Bad token rejected
    bad_tok = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
    )
    assert bad_tok.status_code == 401

    # 3. Wrong login password
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "logic_detective", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # 4. Multi-driver net contention rejected on create (422)
    contention = {
        "name": "Contention Circuit",
        "description": "Invalid multi-driver",
        "circuit_json": {
            "inputs": ["A", "B"],
            "outputs": ["Y"],
            "gates": [
                {"id": "G1", "type": "AND", "inputs": ["A", "B"], "output": "Y"},
                {"id": "G2", "type": "OR", "inputs": ["A", "B"], "output": "Y"},
            ],
        },
    }
    res_cont = client.post("/api/v1/circuits", json=contention, headers=auth_headers)
    assert res_cont.status_code == 422

    # 5. Non-existent circuit returns 404
    not_found = client.get(
        "/api/v1/circuits/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert not_found.status_code == 404

    # 6. Create valid circuit then send invalid simulation & verification payloads
    valid = client.post(
        "/api/v1/circuits",
        json={
            "name": "Simple XOR",
            "description": "Valid circuit",
            "circuit_json": {
                "inputs": ["A", "B"],
                "outputs": ["Y"],
                "gates": [
                    {"id": "G1", "type": "XOR", "inputs": ["A", "B"], "output": "Y"}
                ],
            },
        },
        headers=auth_headers,
    )
    assert valid.status_code == 201
    cid = valid.json()["id"]

    bad_bit = client.post(
        f"/api/v1/circuits/{cid}/simulate",
        json={"inputs": {"A": 2, "B": 0}},
        headers=auth_headers,
    )
    assert bad_bit.status_code == 422

    empty_sim = client.post(
        f"/api/v1/circuits/{cid}/simulate",
        json={},
        headers=auth_headers,
    )
    assert empty_sim.status_code == 400

    unknown_var_verify = client.post(
        f"/api/v1/circuits/{cid}/verify",
        json={"expected_expressions": {"Y": "A ^ Z"}},
        headers=auth_headers,
    )
    assert unknown_var_verify.status_code == 400

    # 7. CORS preflight check for Vite frontend origin
    cors_res = client.options(
        "/api/v1/circuits",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert cors_res.status_code == 200
    assert cors_res.headers.get("access-control-allow-origin") == "http://localhost:5173"
