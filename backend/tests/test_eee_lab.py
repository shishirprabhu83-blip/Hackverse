from __future__ import annotations

from typing import Dict

from fastapi.testclient import TestClient

from app.agent.providers.base import LLMResponse, LLMToolCall
from app.api.v1.agent import get_agent_llm_provider
from app.eee.curriculum import EEE_CURRICULUM_EXPERIMENTS
from app.main import app
from tests.test_agent import ScriptedLLMProvider


def _get_exp(exp_id: str) -> Dict:
    return next(e["circuit_json"] for e in EEE_CURRICULUM_EXPERIMENTS if e["id"] == exp_id)


def test_eee_catalog_and_curriculum_endpoints(client: TestClient) -> None:
    cat = client.get("/api/v1/eee/catalog")
    assert cat.status_code == 200
    cdata = cat.json()
    assert len(cdata["categories"]) == 8
    assert cdata["total_components"] >= 50
    item_types = {i["type"] for i in cdata["items"]}
    for required in (
        "resistor",
        "capacitor",
        "inductor",
        "dc_voltage",
        "ac_voltage",
        "diode",
        "zener_diode",
        "bridge_rectifier",
        "npn_bjt",
        "nmos",
        "opamp",
        "timer_555",
        "buck_converter",
        "dc_motor",
        "induction_motor_3ph",
        "counter_4bit",
        "oscilloscope",
        "digital_multimeter",
    ):
        assert required in item_types

    curr = client.get("/api/v1/eee/curriculum")
    assert curr.status_code == 200
    assert len(curr.json()["subjects"]) == 11


def test_dc_voltage_divider_ohms_law_and_ohmmeter(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    cdef = _get_exp("exp_voltage_divider")
    res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=cdef)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["validation"]["is_valid"] is True
    vout = data["dc_op"]["node_voltages"]["Vout"]
    assert abs(vout - 8.0) < 1e-3
    assert abs(data["dc_op"]["total_power_supplied_w"] - 0.048) < 1e-4

    # Check DMM instrument readout matches 8.0000 V
    dmm = next(i for i in data["instruments"] if i["instrument_type"] == "digital_multimeter")
    assert abs(float(dmm["primary_value"]) - 8.0) < 1e-2

    # Check auto topology detected Voltage Divider
    assert any("Voltage Divider" in t["detected_type"] for t in data["auto_topology"])

    # Check internal source resistance loading: 10V, 2ohm Rint, 8ohm load -> 8V, 1A
    cdef_int = _get_exp("exp_internal_resistance")
    res2 = client.post("/api/v1/eee/simulate", headers=auth_headers, json=cdef_int)
    assert res2.status_code == 200
    d2 = res2.json()
    assert abs(d2["dc_op"]["node_voltages"]["Vload"] - 8.0) < 1e-2
    am = next(i for i in d2["instruments"] if i["instrument_type"] == "ammeter")
    assert abs(float(am["primary_value"]) - 1.0) < 1e-2
    assert len(d2["dc_sweep"]["sweep_values"]) >= 10


def test_rc_ac_bode_rlc_transient_and_nonlinear_semiconductors(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # 1. RC Low-Pass 1kHz AC Bode verification
    rc = _get_exp("exp_rc_lowpass")
    rc_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=rc).json()
    cutoff = rc_res["ac_sweep"]["cutoff_3db_hz"]
    assert cutoff is not None
    assert 800.0 <= cutoff <= 1250.0  # Decades point resolution around 1000 Hz
    assert any("RC" in t["detected_type"] for t in rc_res["auto_topology"])
    assert rc_res["advanced_analysis"]["estimated_thermal_noise_uv_rms"] > 0

    # 2. Series RLC underdamped transient + resonance
    rlc = _get_exp("exp_rlc_resonance")
    rlc_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=rlc).json()
    vcap_trace = rlc_res["transient"]["node_voltages"]["Vcap"]
    assert max(vcap_trace) > 11.5  # Real underdamped overshoot above 10V step!
    assert rlc_res["ac_sweep"]["resonance_hz"] is not None

    # 3. Full-wave bridge rectifier DC smoothing
    bridge = _get_exp("exp_bridge_rectifier")
    br_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=bridge).json()
    vdc_trace = br_res["transient"]["node_voltages"]["V_DC"]
    assert max(vdc_trace) > 13.0  # Rectified from 16.97Vpk minus ~1.4V diode drops

    # 4. Zener diode 5.1V regulation + BJT biasing
    zener_circuit = {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "Vin", "params": {"voltage_v": 12.0}},
            {"id": "rs", "type": "resistor", "label": "Rs", "params": {"resistance_ohm": 220.0}},
            {"id": "zd", "type": "zener_diode", "label": "Z1", "params": {"vz_v": 5.1}},
            {"id": "gnd", "type": "ground", "label": "GND", "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "rs", "target_pin": "p"},
            {"id": "w2", "source_component": "rs", "source_pin": "n", "target_component": "zd", "target_pin": "n", "net_name": "Vz"},
            {"id": "w3", "source_component": "zd", "source_pin": "p", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w4", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
        ],
    }
    z_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=zener_circuit).json()
    assert 4.7 <= z_res["dc_op"]["node_voltages"]["Vz"] <= 5.6

    bjt = _get_exp("exp_bjt_bias")
    b_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=bjt).json()
    assert 0.55 <= b_res["dc_op"]["node_voltages"]["Vb"] <= 0.85


def test_power_electronics_machines_and_sequential_digital(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    buck = _get_exp("exp_buck_converter")
    buck_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=buck).json()
    pe = buck_res["power_electronics"]["primary"]
    assert 10.5 <= pe["vout_avg_v"] <= 12.2
    assert pe["efficiency_pct"] > 85.0

    im = _get_exp("exp_induction_motor")
    im_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=im).json()
    mach = im_res["machine_analysis"]["primary"]
    assert mach["sync_speed_rpm"] == 1500.0
    assert mach["breakdown_torque_nm"] > 20.0
    assert 1300.0 <= mach["operating_point"]["speed_rpm"] <= 1495.0

    seq = _get_exp("exp_seq_counter")
    seq_res = client.post("/api/v1/eee/simulate", headers=auth_headers, json=seq).json()
    assert seq_res["digital_sequential"]["seven_segment_history"][-3:] == ["A", "B", "C"]


def test_validation_error_detection_spice_roundtrip_crud_and_pdf(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    # Missing ground detection
    no_gnd = {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "V1", "params": {"voltage_v": 9}},
            {"id": "r1", "type": "resistor", "label": "R1", "params": {"resistance_ohm": 1000}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "r1", "target_pin": "p"},
            {"id": "w2", "source_component": "v1", "source_pin": "n", "target_component": "r1", "target_pin": "n"},
        ],
    }
    v_res = client.post("/api/v1/eee/validate", headers=auth_headers, json=no_gnd).json()
    assert v_res["is_valid"] is False
    assert v_res["missing_ground"] is True
    assert any(i["code"] == "MISSING_GROUND" for i in v_res["issues"])

    # Short circuit detection
    shorted = {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "V1", "params": {"voltage_v": 12}},
            {"id": "gnd", "type": "ground", "label": "GND", "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w2", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
        ],
    }
    s_res = client.post("/api/v1/eee/validate", headers=auth_headers, json=shorted).json()
    assert s_res["is_valid"] is False
    assert any(i["code"] == "DIRECT_SHORT_CIRCUIT" for i in s_res["issues"])

    # SPICE import round-trip
    spice_imp = client.post(
        "/api/v1/eee/spice/import",
        headers=auth_headers,
        json={"spice_netlist": "* Test\nV1 in 0 DC 10\nR1 in out 1k\nR2 out 0 1k\n"},
    )
    assert spice_imp.status_code == 200
    imp_sim = client.post("/api/v1/eee/simulate", headers=auth_headers, json=spice_imp.json()).json()
    assert any(abs(v - 5.0) < 1e-2 for v in imp_sim["dc_op"]["node_voltages"].values())

    # CRUD + Share + PDF Report
    created = client.post(
        "/api/v1/eee/circuits",
        headers=auth_headers,
        json={"name": "Lab Filter", "folder_name": "Analog", "circuit_json": _get_exp("exp_rc_lowpass")},
    )
    assert created.status_code == 201
    cid = created.json()["id"]
    token = created.json()["share_token"]

    assert client.get(f"/api/v1/eee/shared/{token}").status_code == 404
    client.put(f"/api/v1/eee/circuits/{cid}", headers=auth_headers, json={"is_shared": True})
    assert client.get(f"/api/v1/eee/shared/{token}").status_code == 200

    pdf = client.post(
        "/api/v1/eee/report/pdf",
        headers=auth_headers,
        json={"title": "Lab PDF", "circuit_name": "Lab Filter", "circuit_json": _get_exp("exp_rc_lowpass")},
    )
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-1.")


def test_ai_agent_synthesizes_and_simulates_eee_circuit(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    mock_llm = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="eee_1",
                        name="design_eee_template_circuit",
                        arguments={"template": "rc_low_pass", "cutoff_hz": 1000.0},
                    )
                ]
            ),
            LLMResponse(text="Built and simulated your 1 kHz RC low-pass filter using MNA and Bode sweep."),
        ]
    )
    app.dependency_overrides[get_agent_llm_provider] = lambda: mock_llm
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Build an RC low-pass filter with a cutoff frequency of 1 kHz"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "completed"
        assert any(a["type"] == "navigate" and "/eee-lab/" in a["payload"]["path"] for a in data["ui_actions"])
        saved = client.get("/api/v1/eee/circuits", headers=auth_headers).json()["items"]
        assert any("1000 Hz" in c["name"] for c in saved)
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)


def test_ai_agent_custom_eee_build_live_canvas_and_cross_domain_analytics(
    client: TestClient, auth_headers: Dict[str, str]
) -> None:
    custom_mock = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="eee_c1",
                        name="build_custom_eee_circuit",
                        arguments={
                            "name": "Potentiometer RC Bench",
                            "components": [
                                {"type": "resistor", "params": {"resistance_ohm": 1000.0}},
                                {"type": "variable_resistor", "params": {"resistance_ohm": 5000.0, "wiper_pct": 50.0}},
                                {"type": "capacitor", "params": {"capacitance_f": 10e-6}},
                            ],
                        },
                    )
                ]
            ),
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="eee_c2",
                        name="get_analytics_summary",
                        arguments={"circuit_name": "Potentiometer RC Bench"},
                    )
                ]
            ),
            LLMResponse(text="Built Potentiometer RC Bench with 1kΩ resistor and 5kΩ pot and simulated MNA telemetry."),
        ]
    )
    app.dependency_overrides[get_agent_llm_provider] = lambda: custom_mock
    try:
        res = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={"command": "Build a circuit using resistor, potentiometer, and capacitor"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "completed"
        action_types = [a["type"] for a in body["ui_actions"]]
        assert "navigate" in action_types
        assert "load_eee_circuit_to_canvas" in action_types
        assert "set_eee_simulation_result" in action_types
        assert "ohms" in body["spoken_text"]
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)

    # Also verify live unsaved EEE canvas inspection works with zero DB ID
    live_mock = ScriptedLLMProvider(
        [
            LLMResponse(
                tool_calls=[
                    LLMToolCall(
                        call_id="eee_live",
                        name="simulate_eee_circuit",
                        arguments={"mode": "dc_op"},
                    )
                ]
            ),
            LLMResponse(text="Calculated current on active unsaved bench."),
        ]
    )
    app.dependency_overrides[get_agent_llm_provider] = lambda: live_mock
    try:
        res2 = client.post(
            "/api/v1/agent/command",
            headers=auth_headers,
            json={
                "command": "Calculate the current flowing through this circuit",
                "ui_context": {
                    "current_route": "/eee-lab",
                    "active_circuit_name": "Unsaved Divider",
                    "active_eee_circuit_json": _get_exp("exp_voltage_divider"),
                },
            },
        )
        assert res2.status_code == 200
        d2 = res2.json()
        assert d2["status"] == "completed"
        assert any(a["type"] == "set_eee_simulation_result" for a in d2["ui_actions"])
        assert any(a["type"] == "switch_eee_tab" and a["payload"]["tab"] == "dc" for a in d2["ui_actions"])
    finally:
        app.dependency_overrides.pop(get_agent_llm_provider, None)
