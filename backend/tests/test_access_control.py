"""Automated tests for role mapping, SQLite permission resolution, and 3-tier access."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.access import (
    ROLE_PROFILES,
    EmployeeResolutionError,
    UnknownRoleError,
    VP_EMPLOYEE_IDS,
    can_access,
    filter_authorized_items,
    list_public_roles,
    resolve_employee_access,
)
from app.config import settings
from app.ingestion.documents_loader import chunk_pdf_file


def test_all_34_roles_resolve_in_sqlite_without_exposing_scopes() -> None:
    public_roles = list_public_roles()
    assert len(public_roles) == 34
    for entry in public_roles:
        assert set(entry.keys()) == {"role", "employeeId", "name", "department"}
        ctx = resolve_employee_access(entry["role"])
        assert ctx.emp_id == entry["employeeId"]
        assert ctx.name == entry["name"]
        assert ctx.department == entry["department"]
        assert ctx.is_vp is (ctx.emp_id in VP_EMPLOYEE_IDS)


def test_unknown_role_and_missing_employee_fail_closed(tmp_path: Path) -> None:
    with pytest.raises(UnknownRoleError):
        resolve_employee_access("CEO")
    with pytest.raises(UnknownRoleError):
        resolve_employee_access("")

    # Build a minimal DB missing EMP-052 to verify missing-employee rejection
    db_file = tmp_path / "partial.db"
    with sqlite3.connect(db_file) as conn:
        conn.execute(
            "CREATE TABLE employees (emp_id TEXT PRIMARY KEY, name TEXT, role TEXT, department TEXT, email TEXT)"
        )
        conn.execute(
            "CREATE TABLE role_permissions (perm_id TEXT PRIMARY KEY, emp_id TEXT, permission_scope TEXT, granted_at TEXT, revoked_at TEXT)"
        )
        conn.execute(
            "INSERT INTO employees VALUES ('EMP-002', 'Meera Krishnan', 'VP of Engineering', 'Engineering', 'meera@mwi.in')"
        )
        conn.commit()

    with pytest.raises(EmployeeResolutionError):
        resolve_employee_access("Backend Engineer", db_path=db_file)


def test_per_employee_permissions_and_revocation_at_evaluation_date() -> None:
    # EMP-052 (Backend Engineer) has 0 active scopes (distinct from EMP-003)
    backend_ctx = resolve_employee_access("Backend Engineer")
    assert backend_ctx.emp_id == "EMP-052"
    assert backend_ctx.allowed_scopes == frozenset()
    assert backend_ctx.is_vp is False

    # EMP-087 had prod-sec-admin revoked on 2026-09-01T00:00:00Z
    devops_nov = resolve_employee_access("DevOps Engineer", evaluation_date="2026-11-25")
    assert devops_nov.emp_id == "EMP-087"
    assert "prod-sec-admin" not in devops_nov.allowed_scopes
    assert "staging-deploy" in devops_nov.allowed_scopes

    # Prior to revocation, prod-sec-admin was active
    devops_aug = resolve_employee_access("DevOps Engineer", evaluation_date="2026-08-15")
    assert "prod-sec-admin" in devops_aug.allowed_scopes

    # EMP-034 had infra-ssh revoked on 2026-09-23T22:49:56Z; EMP-024 had staging-deploy revoked 2026-11-01
    build_ctx = resolve_employee_access("Build & Release Engineer")
    assert build_ctx.allowed_scopes == frozenset({"staging-deploy"})

    sys_ctx = resolve_employee_access("Systems Engineer")
    assert sys_ctx.allowed_scopes == frozenset({"infra-ssh"})


def test_three_tier_can_access_and_fail_closed_defaults() -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")
    finance_ctx = resolve_employee_access("Finance Operations Lead")
    vp_eng_ctx = resolve_employee_access("VP of Engineering")
    vp_part_ctx = resolve_employee_access("VP of Partnerships")

    baseline_doc = Document(page_content="Handbook", metadata={"access_tier": "BASELINE"})
    finance_hit = {
        "chunk_id": "fin::0",
        "metadata": {"access_tier": "SCOPE-GATED", "required_scope": "finance-ledger"},
    }
    vp_item = {"access_tier": "VP-TIER"}
    emp_only_item = {"access_tier": "SCOPE-GATED", "allowed_emp_ids": "EMP-052,EMP-040"}
    unassigned_item = {"access_tier": settings.unassigned_access_tier}
    missing_tier = {"source_id": "unknown.pdf"}
    empty_scope_gated = {"access_tier": "SCOPE-GATED", "required_scope": ""}

    # BASELINE visible to everyone
    assert can_access(baseline_doc, backend_ctx) is True
    assert can_access(baseline_doc, finance_ctx) is True

    # SCOPE-GATED enforces exact scope
    assert can_access(finance_hit, backend_ctx) is False
    assert can_access(finance_hit, finance_ctx) is True

    # Participant-only item
    assert can_access(emp_only_item, backend_ctx) is True
    assert can_access(emp_only_item, vp_eng_ctx) is False

    # VP-TIER strictly EMP-001 and EMP-002
    assert can_access(vp_item, vp_eng_ctx) is True
    assert can_access(vp_item, vp_part_ctx) is True
    assert can_access(vp_item, finance_ctx) is False
    assert can_access(vp_item, backend_ctx) is False

    # Fail closed on unassigned, missing, or empty scope
    assert can_access(unassigned_item, vp_eng_ctx) is False
    assert can_access(missing_tier, vp_eng_ctx) is False
    assert can_access(empty_scope_gated, vp_eng_ctx) is False

    filtered = filter_authorized_items(
        [baseline_doc, finance_hit, vp_item, unassigned_item, missing_tier],
        backend_ctx,
    )
    assert filtered == [baseline_doc]


def test_infosec_pdf_nested_parentheses_header_fixed() -> None:
    pdf_path = settings.documents_dir / "Information_Security_Onboarding_Guide.pdf"
    chunks = chunk_pdf_file(pdf_path)
    assert chunks
    assert chunks[0].metadata["classification"] == "Internal - Engineering & IT Security"
    assert chunks[0].metadata["doc_id"] == "SEC-ONB-014"
