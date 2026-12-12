from __future__ import annotations

from typing import Dict

from fastapi.testclient import TestClient

from tests.conftest import FULL_ADDER_JSON


def _create_circuit(
    client: TestClient,
    auth_headers: Dict[str, str],
    name: str,
    circuit_json: dict,
) -> str:
    res = client.post(
        "/api/v1/circuits",
        json={"name": name, "description": name, "circuit_json": circuit_json},
        headers=auth_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_all_seven_gate_types_simulation(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    all_gates = {
        "inputs": ["A", "B"],
        "outputs": ["Y_AND", "Y_OR", "Y_NOT", "Y_NAND", "Y_NOR", "Y_XOR", "Y_XNOR"],
        "gates": [
            {"id": "G_AND", "type": "AND", "inputs": ["A", "B"], "output": "Y_AND"},
            {"id": "G_OR", "type": "OR", "inputs": ["A", "B"], "output": "Y_OR"},
            {"id": "G_NOT", "type": "NOT", "inputs": ["A"], "output": "Y_NOT"},
            {"id": "G_NAND", "type": "NAND", "inputs": ["A", "B"], "output": "Y_NAND"},
            {"id": "G_NOR", "type": "NOR", "inputs": ["A", "B"], "output": "Y_NOR"},
            {"id": "G_XOR", "type": "XOR", "inputs": ["A", "B"], "output": "Y_XOR"},
            {"id": "G_XNOR", "type": "XNOR", "inputs": ["A", "B"], "output": "Y_XNOR"},
        ],
    }
    cid = _create_circuit(client, auth_headers, "All 7 Gates", all_gates)
    sim = client.post(
        f"/api/v1/circuits/{cid}/simulate",
        json={"inputs": {"A": 1, "B": 0}},
        headers=auth_headers,
    )
    assert sim.status_code == 200
    outs = sim.json()["results"][0]["outputs"]
    assert outs == {
        "Y_AND": 0,
        "Y_OR": 1,
        "Y_NOT": 0,
        "Y_NAND": 1,
        "Y_NOR": 0,
        "Y_XOR": 1,
        "Y_XNOR": 0,
    }


def test_truth_table_and_automated_verification(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    cid = _create_circuit(client, auth_headers, "Full Adder", FULL_ADDER_JSON)

    tt = client.get(f"/api/v1/circuits/{cid}/truth-table", headers=auth_headers)
    assert tt.status_code == 200
    tt_data = tt.json()
    assert tt_data["total_rows"] == 8
    # Row 1,1,1 -> Sum=1, Cout=1
    last_row = tt_data["rows"][-1]
    assert last_row["inputs"] == {"A": 1, "B": 1, "Cin": 1}
    assert last_row["outputs"] == {"Sum": 1, "Cout": 1}

    # Verify against Boolean expressions (PASS)
    verify_pass = client.post(
        f"/api/v1/circuits/{cid}/verify",
        json={
            "expected_expressions": {
                "Sum": "A ^ B ^ Cin",
                "Cout": "(A & B) | (Cin & (A ^ B))",
            }
        },
        headers=auth_headers,
    )
    assert verify_pass.status_code == 200
    assert verify_pass.json()["passed"] is True
    assert verify_pass.json()["accuracy_pct"] == 100.0

    # Verify against buggy expression (FAIL with counterexamples)
    verify_fail = client.post(
        f"/api/v1/circuits/{cid}/verify",
        json={"expected_expressions": {"Sum": "A & B & Cin", "Cout": "A | B"}},
        headers=auth_headers,
    )
    assert verify_fail.status_code == 200
    assert verify_fail.json()["passed"] is False
    assert verify_fail.json()["failed_cases"] > 0
    assert len(verify_fail.json()["mismatches"]) > 0


def test_boolean_simplification_and_equivalence_checking(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # Redundant circuit: Y = (A & B) | (A & ~B)  -> simplifies to A
    redundant = {
        "inputs": ["A", "B"],
        "outputs": ["Y"],
        "gates": [
            {"id": "G1", "type": "NOT", "inputs": ["B"], "output": "nB"},
            {"id": "G2", "type": "AND", "inputs": ["A", "B"], "output": "T1"},
            {"id": "G3", "type": "AND", "inputs": ["A", "nB"], "output": "T2"},
            {"id": "G4", "type": "OR", "inputs": ["T1", "T2"], "output": "Y"},
        ],
    }
    cid = _create_circuit(client, auth_headers, "Redundant Logic", redundant)

    simp = client.post(
        f"/api/v1/circuits/{cid}/simplify",
        json={"form": "dnf", "synthesize_netlist": True},
        headers=auth_headers,
    )
    assert simp.status_code == 200
    simp_data = simp.json()
    assert simp_data["outputs"][0]["simplified_dnf"] == "A"
    assert simp_data["overall_reduction_pct"] > 50.0

    # De Morgan equivalence check: ~(A & B) == (~A) | (~B)
    nand_circuit = {
        "inputs": ["A", "B"],
        "outputs": ["Y"],
        "gates": [{"id": "G1", "type": "NAND", "inputs": ["A", "B"], "output": "Y"}],
    }
    demorgan_circuit = {
        "inputs": ["A", "B"],
        "outputs": ["Y"],
        "gates": [
            {"id": "N1", "type": "NOT", "inputs": ["A"], "output": "nA"},
            {"id": "N2", "type": "NOT", "inputs": ["B"], "output": "nB"},
            {"id": "O1", "type": "OR", "inputs": ["nA", "nB"], "output": "Y"},
        ],
    }
    cid_nand = _create_circuit(client, auth_headers, "NAND", nand_circuit)
    eq_ok = client.post(
        f"/api/v1/circuits/{cid_nand}/equivalence",
        json={"target_circuit_json": demorgan_circuit},
        headers=auth_headers,
    )
    assert eq_ok.status_code == 200
    assert eq_ok.json()["equivalent"] is True

    # Non-equivalent check should return a counterexample
    eq_bad = client.post(
        f"/api/v1/circuits/{cid_nand}/equivalence",
        json={"target_expressions": {"Y": "A ^ B"}},
        headers=auth_headers,
    )
    assert eq_bad.status_code == 200
    assert eq_bad.json()["equivalent"] is False
    assert eq_bad.json()["checked_outputs"][0]["counterexample"] == {"A": 0, "B": 0}


def test_atpg_reduction_fault_sim_timing_analytics_and_pdf(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    cid = _create_circuit(client, auth_headers, "Full Adder Suite", FULL_ADDER_JSON)

    # 1. ATPG generation & reduction
    atpg = client.post(
        f"/api/v1/circuits/{cid}/test-vectors/generate",
        json={
            "strategy": "atpg",
            "fault_models": ["SA0", "SA1"],
            "reduce_vectors": True,
        },
        headers=auth_headers,
    )
    assert atpg.status_code == 200
    atpg_data = atpg.json()
    assert atpg_data["fault_coverage_pct"] == 100.0
    assert atpg_data["reduced_count"] <= atpg_data["original_count"]

    # 2. Exhaustive compaction test
    exhaustive_vecs = [
        {"A": a, "B": b, "Cin": c}
        for a in (0, 1)
        for b in (0, 1)
        for c in (0, 1)
    ]
    comp = client.post(
        f"/api/v1/circuits/{cid}/test-vectors/reduce",
        json={"vectors": exhaustive_vecs, "fault_models": ["SA0", "SA1"]},
        headers=auth_headers,
    )
    assert comp.status_code == 200
    assert comp.json()["reduced_count"] < 8
    assert comp.json()["fault_coverage_pct"] == 100.0

    # 3. Fault simulation (SA0, SA1, GATE_MUTATION, BRIDGING_AND)
    fs = client.post(
        f"/api/v1/circuits/{cid}/fault-simulation",
        json={
            "test_vectors": exhaustive_vecs,
            "fault_models": ["SA0", "SA1", "GATE_MUTATION", "BRIDGING_AND"],
        },
        headers=auth_headers,
    )
    assert fs.status_code == 200
    fs_data = fs.json()
    assert fs_data["total_faults"] > 20
    assert fs_data["fault_coverage_pct"] > 90.0

    # 4. Timing analysis
    timing = client.get(f"/api/v1/circuits/{cid}/timing", headers=auth_headers)
    assert timing.status_code == 200
    t_data = timing.json()
    assert t_data["logic_depth"] == 3
    assert len(t_data["critical_path"]) >= 3
    assert t_data["estimated_critical_path_delay_ns"] > 0

    # 5. Analytics overview & circuit analytics
    ov = client.get("/api/v1/analytics/overview", headers=auth_headers)
    assert ov.status_code == 200
    assert ov.json()["total_circuits"] >= 1
    assert ov.json()["total_fault_simulations"] >= 1

    ca = client.get(f"/api/v1/analytics/circuits/{cid}", headers=auth_headers)
    assert ca.status_code == 200
    assert ca.json()["latest_fault_coverage_pct"] is not None

    # 6. PDF report generation via ReportLab
    pdf_res = client.post(
        f"/api/v1/circuits/{cid}/report/pdf",
        json={"title": "Full Adder Verification Audit"},
        headers=auth_headers,
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")
    assert len(pdf_res.content) > 1500

    reports_list = client.get("/api/v1/reports", headers=auth_headers)
    assert reports_list.status_code == 200
    assert reports_list.json()["total"] >= 1

    runs_list = client.get(f"/api/v1/runs?circuit_id={cid}", headers=auth_headers)
    assert runs_list.status_code == 200
    assert runs_list.json()["total"] >= 2

    fsims = client.get(f"/api/v1/circuits/{cid}/fault-simulations", headers=auth_headers)
    assert fsims.status_code == 200
    assert fsims.json()["total"] >= 1
