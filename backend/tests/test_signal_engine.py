from __future__ import annotations

from fastapi.testclient import TestClient

from app.engine.signal_engine import compute_gaap_bridge
from app.main import app
from evals.run_evals import run_eval_suite


def test_eval_harness_passes_100_percent():
    summary = run_eval_suite()
    assert summary["total"] == 12
    assert summary["passed"] == 12
    assert summary["pass_rate_pct"] == 100.0


def test_deterministic_gaap_bridge_exact_math():
    bridge = compute_gaap_bridge(
        {
            "prior_gaap_op_inc_m": 1000.0,
            "curr_gaap_op_inc_m": 1100.0,
            "prior_da_m": 200.0,
            "curr_da_m": 220.0,
            "prior_addback_m": 50.0,
            "curr_addback_m": 80.0,
            "addback_label": "Restructuring",
        }
    )
    assert bridge["prior_adj_ebitda_m"] == 1250.0
    assert bridge["curr_adj_ebitda_m"] == 1400.0
    assert bridge["qoq_adj_ebitda_pct"] == 12.0


def test_rbac_blocks_public_role_from_restricted_deal_room():
    client = TestClient(app)
    r_pub = client.get("/api/issuers/DEAL_X", headers={"X-RBAC-Role": "public"})
    assert r_pub.status_code == 403
    assert r_pub.headers.get("X-Data-Retention") == "zero"

    r_res = client.get("/api/issuers/DEAL_X", headers={"X-RBAC-Role": "restricted"})
    assert r_res.status_code == 200
    assert r_res.json()["ticker"] == "DEAL_X"


def test_hitl_feedback_persists_to_sqlite():
    client = TestClient(app)
    r = client.post(
        "/api/hitl/feedback",
        json={
            "ticker": "DE",
            "quote_id": "DE-Q4-01",
            "action": "override",
            "analyst_note": "Downgrade severity from High to Watch after dealer channel check",
        },
    )
    assert r.status_code == 200
    assert r.json()["total_traces"] >= 1


def test_qa_requires_valid_code():
    client = TestClient(app)
    r = client.post(
        "/api/qa",
        json={"ticker": "DE", "question": "What drove Q4 Adjusted EBITDA?", "access_code": "INVALID"},
    )
    assert r.status_code == 403
