from __future__ import annotations

from typing import Dict

from fastapi.testclient import TestClient

from tests.conftest import FULL_ADDER_JSON


def test_health_check(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_auth_register_login_refresh_and_me(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "alice@example.com",
            "username": "alice",
            "password": "SecurePass123!",
            "full_name": "Alice Engineer",
        },
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["user"]["username"] == "alice"
    assert body["token_type"] == "bearer"

    # Duplicate email (including mixed case) should return 409
    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "ALICE@example.com",
            "username": "alice2",
            "password": "SecurePass123!",
        },
    )
    assert dup.status_code == 409

    # JSON login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "alice", "password": "SecurePass123!"},
    )
    assert login_res.status_code == 200
    tokens = login_res.json()

    # OAuth2 password form login
    oauth_res = client.post(
        "/api/v1/auth/token",
        data={"username": "alice@example.com", "password": "SecurePass123!"},
    )
    assert oauth_res.status_code == 200

    # Refresh token
    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refresh_res.status_code == 200
    new_access = refresh_res.json()["access_token"]

    # /me endpoint
    me_res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"


def test_circuit_validation_errors(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # 1. Cycle detection
    cyclic = {
        "inputs": ["A"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "AND", "inputs": ["A", "N2"], "output": "N1"},
            {"id": "G2", "type": "OR", "inputs": ["N1", "A"], "output": "N2"},
            {"id": "G3", "type": "NOT", "inputs": ["N2"], "output": "Y"},
        ],
    }
    res_cycle = client.post("/api/v1/circuits/validate", json=cyclic, headers=auth_headers)
    assert res_cycle.status_code == 200
    assert res_cycle.json()["is_valid"] is False
    assert any("cycle" in err.lower() for err in res_cycle.json()["errors"])

    # 2. Invalid NOT gate arity & undefined net
    bad_arity = {
        "inputs": ["A", "B"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "NOT", "inputs": ["A", "B"], "output": "Y"},
        ],
    }
    res_arity = client.post("/api/v1/circuits/validate", json=bad_arity, headers=auth_headers)
    assert res_arity.status_code == 200
    assert res_arity.json()["is_valid"] is False
    assert any("exactly 1 input" in err for err in res_arity.json()["errors"])


def test_circuit_crud_and_ownership_isolation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    create_res = client.post(
        "/api/v1/circuits",
        json={
            "name": "1-Bit Full Adder",
            "description": "Standard 5-gate combinational full adder",
            "circuit_json": FULL_ADDER_JSON,
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    created = create_res.json()
    cid = created["id"]
    assert created["gate_count"] == 5
    assert created["logic_depth"] == 3
    assert created["estimated_delay_ns"] > 0

    list_res = client.get("/api/v1/circuits", headers=auth_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    update_res = client.patch(
        f"/api/v1/circuits/{cid}",
        json={"name": "Full Adder v2"},
        headers=auth_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["name"] == "Full Adder v2"

    # Register second user and confirm permission denied
    other = client.post(
        "/api/v1/auth/register",
        json={
            "email": "bob@example.com",
            "username": "bob_user",
            "password": "BobPassword123!",
        },
    )
    bob_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    forbidden = client.get(f"/api/v1/circuits/{cid}", headers=bob_headers)
    assert forbidden.status_code == 403

    del_res = client.delete(f"/api/v1/circuits/{cid}", headers=auth_headers)
    assert del_res.status_code == 204
    missing = client.get(f"/api/v1/circuits/{cid}", headers=auth_headers)
    assert missing.status_code == 404
