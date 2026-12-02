"""Integration tests for FastAPI server.py and app/routes endpoints."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from server import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def test_health_and_roles_endpoints(client: TestClient) -> None:
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    health_data = health_res.json()
    assert health_data["status"] == "ok"
    assert health_data["roles_count"] == 34

    roles_res = client.get("/api/roles")
    assert roles_res.status_code == 200
    roles_data = roles_res.json()
    assert len(roles_data) == 34
    assert set(roles_data[0].keys()) == {"role", "employeeId", "name", "department"}


def test_classify_route_returns_probabilities_and_prints_report(
    client: TestClient,
    capsys: pytest.CaptureFixture[str],
) -> None:
    resp = client.post(
        "/api/classify",
        json={
            "role": "Backend Engineer",
            "question": "Show me Q3 financial summary revenue and creator payout amounts.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["employee"]["emp_id"] == "EMP-052"
    assert body["employee"]["active_scopes"] == []
    assert body["decision"] == "DENY_UNAUTHORIZED"
    assert body["allow_retrieval"] is False
    assert len(body["probabilities"]) == 11
    assert body["probabilities"][0]["domain_id"] == "finance_payouts"
    assert body["probabilities"][0]["probability"] >= 0.7

    captured = capsys.readouterr().out
    assert "[ROLE CLASSIFICATION]" in captured
    assert "EMP-052" in captured
    assert "finance_payouts" in captured


def test_chat_route_connects_frontend_contract(
    client: TestClient,
    capsys: pytest.CaptureFixture[str],
) -> None:
    resp = client.post(
        "/api/chat",
        json={
            "role": "Finance Operations Lead",
            "question": "Show me Q3 financial summary revenue and creator payout amounts.",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "**Answer**" in body["answer"]
    assert "**Supporting Evidence**" in body["answer"]
    assert len(body["sources"]) > 0
    assert all(src["isPreview"] is False for src in body["sources"])
    assert "grouped_evidence" in body
    assert body["retrieval"]["executed"] is True
    assert body["retrieval"]["total_count"] == len(body["sources"])
    assert body["classification"]["decision"] == "ALLOW"
    assert body["classification"]["emp_id"] == "EMP-040"
    assert body["classification"]["thresholds"]["t_high"] == 0.7
    assert len(body["classification"]["probabilities"]) == 11

    captured = capsys.readouterr().out
    assert "[QUERY ANALYZER]" in captured
    assert "[PARALLEL RETRIEVAL]" in captured

    # Unauthorized role on restricted topic returns 0 sources
    denied_resp = client.post(
        "/api/chat",
        json={
            "role": "Backend Engineer",
            "question": "Show me Q3 financial summary revenue and creator payout amounts.",
        },
    )
    assert denied_resp.status_code == 200
    denied_body = denied_resp.json()
    assert denied_body["classification"]["decision"] == "DENY_UNAUTHORIZED"
    assert denied_body["sources"] == []
    assert denied_body["retrieval"]["executed"] is False


def test_unknown_role_rejected_with_400(client: TestClient) -> None:
    resp = client.post(
        "/api/classify",
        json={"role": "CEO", "question": "Show all payouts"},
    )
    assert resp.status_code == 400


def test_cors_allows_vite_frontend_origin(client: TestClient) -> None:
    resp = client.options(
        "/api/chat",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert resp.status_code == 200
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
