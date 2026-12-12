from __future__ import annotations

from typing import Dict

from fastapi.testclient import TestClient


def test_every_gate_against_exhaustive_truth_tables(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verify all 7 gate types (2-input and 3-input + NOT) against exact Boolean truth tables."""
    # 1. 2-input + NOT gate circuit
    two_in = {
        "inputs": ["A", "B"],
        "outputs": ["Y_NOT", "Y_AND", "Y_OR", "Y_NAND", "Y_NOR", "Y_XOR", "Y_XNOR"],
        "gates": [
            {"id": "G1", "type": "NOT", "inputs": ["A"], "output": "Y_NOT"},
            {"id": "G2", "type": "AND", "inputs": ["A", "B"], "output": "Y_AND"},
            {"id": "G3", "type": "OR", "inputs": ["A", "B"], "output": "Y_OR"},
            {"id": "G4", "type": "NAND", "inputs": ["A", "B"], "output": "Y_NAND"},
            {"id": "G5", "type": "NOR", "inputs": ["A", "B"], "output": "Y_NOR"},
            {"id": "G6", "type": "XOR", "inputs": ["A", "B"], "output": "Y_XOR"},
            {"id": "G7", "type": "XNOR", "inputs": ["A", "B"], "output": "Y_XNOR"},
        ],
    }
    res2 = client.post(
        "/api/v1/circuits",
        json={"name": "All 2-Input Gates", "description": "", "circuit_json": two_in},
        headers=auth_headers,
    )
    assert res2.status_code == 201
    cid2 = res2.json()["id"]

    tt2 = client.get(f"/api/v1/circuits/{cid2}/truth-table", headers=auth_headers)
    assert tt2.status_code == 200
    rows2 = tt2.json()["rows"]
    assert len(rows2) == 4
    for row in rows2:
        a, b = row["inputs"]["A"], row["inputs"]["B"]
        assert row["outputs"] == {
            "Y_NOT": 1 - a,
            "Y_AND": a & b,
            "Y_OR": a | b,
            "Y_NAND": 1 - (a & b),
            "Y_NOR": 1 - (a | b),
            "Y_XOR": a ^ b,
            "Y_XNOR": 1 - (a ^ b),
        }

    # 2. 3-input gate circuit
    three_in = {
        "inputs": ["A", "B", "C"],
        "outputs": ["Y_AND3", "Y_OR3", "Y_NAND3", "Y_NOR3", "Y_XOR3", "Y_XNOR3"],
        "gates": [
            {"id": "G1", "type": "AND", "inputs": ["A", "B", "C"], "output": "Y_AND3"},
            {"id": "G2", "type": "OR", "inputs": ["A", "B", "C"], "output": "Y_OR3"},
            {"id": "G3", "type": "NAND", "inputs": ["A", "B", "C"], "output": "Y_NAND3"},
            {"id": "G4", "type": "NOR", "inputs": ["A", "B", "C"], "output": "Y_NOR3"},
            {"id": "G5", "type": "XOR", "inputs": ["A", "B", "C"], "output": "Y_XOR3"},
            {"id": "G6", "type": "XNOR", "inputs": ["A", "B", "C"], "output": "Y_XNOR3"},
        ],
    }
    res3 = client.post(
        "/api/v1/circuits",
        json={"name": "All 3-Input Gates", "description": "", "circuit_json": three_in},
        headers=auth_headers,
    )
    assert res3.status_code == 201
    cid3 = res3.json()["id"]
    tt3 = client.get(f"/api/v1/circuits/{cid3}/truth-table", headers=auth_headers)
    assert tt3.status_code == 200
    rows3 = tt3.json()["rows"]
    assert len(rows3) == 8
    for row in rows3:
        a, b, c = row["inputs"]["A"], row["inputs"]["B"], row["inputs"]["C"]
        assert row["outputs"] == {
            "Y_AND3": a & b & c,
            "Y_OR3": a | b | c,
            "Y_NAND3": 1 - (a & b & c),
            "Y_NOR3": 1 - (a | b | c),
            "Y_XOR3": a ^ b ^ c,
            "Y_XNOR3": 1 - (a ^ b ^ c),
        }


def test_multigate_multioutput_decoder_and_disconnected_warnings(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verify multi-output 2-to-4 decoder and warnings on disconnected inputs / dangling gates."""
    decoder = {
        "inputs": ["EN", "A1", "A0"],
        "outputs": ["D0", "D1", "D2", "D3"],
        "gates": [
            {"id": "N1", "type": "NOT", "inputs": ["A1"], "output": "nA1"},
            {"id": "N0", "type": "NOT", "inputs": ["A0"], "output": "nA0"},
            {"id": "G0", "type": "AND", "inputs": ["EN", "nA1", "nA0"], "output": "D0"},
            {"id": "G1", "type": "AND", "inputs": ["EN", "nA1", "A0"], "output": "D1"},
            {"id": "G2", "type": "AND", "inputs": ["EN", "A1", "nA0"], "output": "D2"},
            {"id": "G3", "type": "AND", "inputs": ["EN", "A1", "A0"], "output": "D3"},
        ],
    }
    create_res = client.post(
        "/api/v1/circuits",
        json={"name": "2-to-4 Decoder", "description": "Multi-output", "circuit_json": decoder},
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    cid = create_res.json()["id"]

    verify = client.post(
        f"/api/v1/circuits/{cid}/verify",
        json={
            "expected_expressions": {
                "D0": "EN & ~A1 & ~A0",
                "D1": "EN & ~A1 & A0",
                "D2": "EN & A1 & ~A0",
                "D3": "EN & A1 & A0",
            }
        },
        headers=auth_headers,
    )
    assert verify.status_code == 200
    assert verify.json()["passed"] is True
    assert verify.json()["total_cases_checked"] == 8

    # Disconnected primary input & dangling gate warnings
    disconnected = {
        "inputs": ["A", "B", "UNUSED_IN"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "AND", "inputs": ["A", "B"], "output": "Y"},
            {"id": "G_DANGLE", "type": "OR", "inputs": ["A", "B"], "output": "DEAD_NET"},
        ],
    }
    val = client.post("/api/v1/circuits/validate", json=disconnected, headers=auth_headers)
    assert val.status_code == 200
    assert val.json()["is_valid"] is True
    warnings_text = " ".join(val.json()["warnings"])
    assert "UNUSED_IN" in warnings_text
    assert "G_DANGLE" in warnings_text


def test_invalid_connections_cycles_and_reserved_nets(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verify rejection of invalid connections, self-loops, 3-gate cycles, and reserved nets."""
    invalid_cases = [
        # Gate driving a primary input
        {
            "inputs": ["A", "B"],
            "outputs": ["Y"],
            "gates": [{"id": "G1", "type": "AND", "inputs": ["A", "B"], "output": "A"}],
        },
        # Undefined net & undefined primary output
        {
            "inputs": ["A"],
            "outputs": ["MISSING_OUT"],
            "gates": [{"id": "G1", "type": "NOT", "inputs": ["GHOST_NET"], "output": "N1"}],
        },
        # Reserved constant '0' as primary input
        {
            "inputs": ["0", "A"],
            "outputs": ["Y"],
            "gates": [{"id": "G1", "type": "AND", "inputs": ["0", "A"], "output": "Y"}],
        },
        # Self-loop
        {
            "inputs": ["A"],
            "outputs": ["Y"],
            "gates": [{"id": "G1", "type": "AND", "inputs": ["A", "Y"], "output": "Y"}],
        },
        # 3-gate combinational cycle
        {
            "inputs": ["A"],
            "outputs": ["N3"],
            "gates": [
                {"id": "G1", "type": "AND", "inputs": ["A", "N3"], "output": "N1"},
                {"id": "G2", "type": "NOT", "inputs": ["N1"], "output": "N2"},
                {"id": "G3", "type": "OR", "inputs": ["N2", "A"], "output": "N3"},
            ],
        },
    ]

    for netlist in invalid_cases:
        val = client.post("/api/v1/circuits/validate", json=netlist, headers=auth_headers)
        assert val.status_code == 200
        assert val.json()["is_valid"] is False
        assert len(val.json()["errors"]) >= 1

        create = client.post(
            "/api/v1/circuits",
            json={"name": "Invalid", "description": "", "circuit_json": netlist},
            headers=auth_headers,
        )
        assert create.status_code == 422


def test_security_bcrypt_limit_sympy_injection_xml_pdf_and_idor(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    """Verify security hardening across auth, SymPy parser, ReportLab XML escaping, and IDOR."""
    # 1. Over-72-byte password returns clean 422 instead of bcrypt ValueError 500
    long_pw = client.post(
        "/api/v1/auth/register",
        json={
            "email": "longpw@example.com",
            "username": "longpw_user",
            "password": "A" * 80,
        },
    )
    assert long_pw.status_code == 422

    # 2. Create circuit with XML special chars (&, <, >) in name and description
    c_res = client.post(
        "/api/v1/circuits",
        json={
            "name": "A & B < Comparator > Gate",
            "description": "Checks A < B & B > 0 with <special> tags",
            "circuit_json": {
                "inputs": ["A", "B"],
                "outputs": ["Y"],
                "gates": [
                    {"id": "G1", "type": "AND", "inputs": ["A", "B"], "output": "Y"}
                ],
            },
        },
        headers=auth_headers,
    )
    assert c_res.status_code == 201
    cid = c_res.json()["id"]

    # 3. SymPy parser blocks dangerous tokens / exponentiation DoS
    for bad_expr in ["A ** 9999999", "A.__class__", "A; import os", "A & " * 300]:
        bad_verify = client.post(
            f"/api/v1/circuits/{cid}/verify",
            json={"expected_expressions": {"Y": bad_expr}},
            headers=auth_headers,
        )
        assert bad_verify.status_code == 400

    # 4. ReportLab PDF succeeds even with XML special chars in title & description
    pdf_res = client.post(
        f"/api/v1/circuits/{cid}/report/pdf",
        json={"title": "Audit: A & B < C > D <script>alert(1)</script>"},
        headers=auth_headers,
    )
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-")

    # 5. Cross-user IDOR isolation across all circuit-scoped endpoints
    other = client.post(
        "/api/v1/auth/register",
        json={
            "email": "attacker@example.com",
            "username": "attacker",
            "password": "AttackerPassword123!",
        },
    )
    assert other.status_code == 201
    attacker_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    # Attacker creates their own circuit, then tries to compare against victim's cid
    atk_c = client.post(
        "/api/v1/circuits",
        json={
            "name": "Attacker Circuit",
            "description": "",
            "circuit_json": {
                "inputs": ["A", "B"],
                "outputs": ["Y"],
                "gates": [
                    {"id": "G1", "type": "OR", "inputs": ["A", "B"], "output": "Y"}
                ],
            },
        },
        headers=attacker_headers,
    )
    atk_cid = atk_c.json()["id"]

    assert (
        client.post(
            f"/api/v1/circuits/{atk_cid}/equivalence",
            json={"target_circuit_id": cid},
            headers=attacker_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/circuits/{cid}/fault-simulations", headers=attacker_headers
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/runs?circuit_id={cid}", headers=attacker_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/circuits/{cid}/report/pdf",
            json={"title": "Steal"},
            headers=attacker_headers,
        ).status_code
        == 403
    )
