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
    EmployeeAccessContext,
    EmployeeResolutionError,
    UnknownRoleError,
    VP_EMPLOYEE_IDS,
    can_access,
    can_access_email,
    can_access_log,
    can_access_slack,
    can_access_sql_table,
    can_perform_action,
    can_read,
    filter_authorized_items,
    filter_sql_row,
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


def test_vp_cross_department_read_access_across_departments() -> None:
    vp_part = resolve_employee_access("VP of Partnerships")  # EMP-001
    vp_eng = resolve_employee_access("VP of Engineering")    # EMP-002

    assert "finance-ledger" not in vp_part.allowed_scopes
    assert "finance-ledger" not in vp_eng.allowed_scopes
    assert "hr-directory" not in vp_part.allowed_scopes
    assert "dmca-review" not in vp_eng.allowed_scopes

    dept_items = [
        {"access_tier": "SCOPE-GATED", "required_scope": "finance-ledger"},
        {"access_tier": "SCOPE-GATED", "required_scope": "payout-read"},
        {"access_tier": "SCOPE-GATED", "required_scope": "repo-write, staging-deploy", "scope_match_mode": "ANY"},
        {"access_tier": "SCOPE-GATED", "required_scope": "dmca-review"},
        {"access_tier": "SCOPE-GATED", "required_scope": "hr-directory"},
        {"access_tier": "SCOPE-GATED", "required_scope": "mod-read, fraud-override", "scope_match_mode": "ANY"},
        {"access_tier": "VP-TIER"},
    ]

    for item in dept_items:
        assert can_read(item, vp_part) is True
        assert can_read(item, vp_eng) is True
        assert can_access(item, vp_part) is True
        assert can_access(item, vp_eng) is True


def test_non_vp_and_lead_titles_do_not_bypass_department_scopes() -> None:
    backend_ctx = resolve_employee_access("Backend Engineer")          # EMP-052 (0 scopes)
    ap_ctx = resolve_employee_access("Accounts Payable Specialist")    # EMP-007 (finance-ledger, payout-read)
    mod_ctx = resolve_employee_access("Content Moderator")             # EMP-006 (mod-read, mod-write)
    mod_lead_ctx = resolve_employee_access("Moderation Lead")          # EMP-054 (fraud-override, mod-write)

    finance_doc = {"access_tier": "SCOPE-GATED", "required_scope": "finance-ledger"}
    payout_approve_doc = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "payout-read, payout-approve",
        "scope_match_mode": "ALL",
    }
    payout_any_doc = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "payout-read, payout-approve",
        "scope_match_mode": "ANY",
    }
    fraud_doc = {"access_tier": "SCOPE-GATED", "required_scope": "fraud-override"}
    hr_doc = {"access_tier": "SCOPE-GATED", "required_scope": "hr-directory"}

    # EMP-052 denied on all scope-gated docs
    for item in (finance_doc, payout_any_doc, fraud_doc, hr_doc):
        assert can_read(item, backend_ctx) is False

    # EMP-007 can read finance/payout-read, fails ALL requiring payout-approve, fails HR
    assert can_read(finance_doc, ap_ctx) is True
    assert can_read(payout_any_doc, ap_ctx) is True
    assert can_read(payout_approve_doc, ap_ctx) is False
    assert can_read(hr_doc, ap_ctx) is False

    # EMP-006 cannot read fraud-override without fraud-override scope
    assert can_read(fraud_doc, mod_ctx) is False

    # "Lead" title does not grant Finance or HR cross-department read access
    assert can_read(finance_doc, mod_lead_ctx) is False
    assert can_read(hr_doc, mod_lead_ctx) is False

    # Invalid scope_match_mode fails closed
    assert can_read(
        {"access_tier": "SCOPE-GATED", "required_scope": "finance-ledger", "scope_match_mode": "INVALID"},
        ap_ctx,
    ) is False


def test_action_permissions_remain_separate_from_vp_read_access() -> None:
    vp_part = resolve_employee_access("VP of Partnerships")  # EMP-001
    vp_eng = resolve_employee_access("VP of Engineering")    # EMP-002
    ap_ctx = resolve_employee_access("Accounts Payable Specialist")  # EMP-007 (read only, no approve)
    fin_lead = resolve_employee_access("Finance Operations Lead")    # EMP-040 (has payout-approve)
    mod_lead = resolve_employee_access("Moderation Lead")            # EMP-054 (has fraud-override)
    rel_mgr = resolve_employee_access("Release Manager")             # EMP-022 (has prod-release)

    for vp_ctx in (vp_part, vp_eng):
        assert can_perform_action("payout-approve", vp_ctx) is False
        assert can_perform_action("fraud-override", vp_ctx) is False
        assert can_perform_action("prod-release", vp_ctx) is False
        assert can_perform_action("comms-publish", vp_ctx) is False
        assert can_perform_action("onboarding-admin", vp_ctx) is False
        assert can_perform_action("", vp_ctx) is False

    # EMP-002 legitimately holds repo-write in SQLite, while EMP-001 does not
    assert can_perform_action("repo-write", vp_eng) is True
    assert can_perform_action("repo-write", vp_part) is False

    # Read access does not grant operational action permission
    assert can_read({"access_tier": "SCOPE-GATED", "required_scope": "payout-read"}, ap_ctx) is True
    assert can_perform_action("payout-approve", ap_ctx) is False

    # Authorized action holders pass
    assert can_perform_action("payout-approve", fin_lead) is True
    assert can_perform_action("fraud-override", mod_lead) is True
    assert can_perform_action("prod-release", rel_mgr) is True


def test_explicit_restrictions_secrets_and_fail_closed_boundaries() -> None:
    vp_part = resolve_employee_access("VP of Partnerships")
    vp_eng = resolve_employee_access("VP of Engineering")
    hr_ctx = resolve_employee_access("People Operations Partner")  # EMP-011 (hr-directory)
    sre_ctx = resolve_employee_access("On-Call SRE Lead")          # EMP-015 (prod-sec-admin)

    restricted_hr_record = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "hr-directory",
        "is_restricted": True,
        "sensitivity": "RESTRICTED_HR",
    }
    vp_blocked_legal = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "dmca-review",
        "vp_read_allowed": False,
    }
    secret_item = {
        "access_tier": "BASELINE",
        "contains_secrets": True,
    }
    cred_item = {
        "access_tier": "VP-TIER",
        "sensitivity": "CREDENTIALS",
    }

    # Explicitly restricted HR records denied to VPs, allowed to authorized HR holder
    assert can_read(restricted_hr_record, vp_part) is False
    assert can_read(restricted_hr_record, vp_eng) is False
    assert can_read(restricted_hr_record, hr_ctx) is True

    # vp_read_allowed=False overrides VP bypass
    assert can_read(vp_blocked_legal, vp_part) is False
    assert can_read(vp_blocked_legal, vp_eng) is False

    # Credentials and secrets are never exposed even to VPs or scoped admins
    assert can_read(secret_item, vp_eng) is False
    assert can_read(secret_item, sre_ctx) is False
    assert can_read(cred_item, vp_part) is False
    assert can_read(cred_item, vp_eng) is False

    # Spoofed is_vp=True on non-VP emp_id cannot elevate privileges
    spoofed_vp = EmployeeAccessContext(
        emp_id="EMP-052",
        name="Aarav Shetty",
        role="Backend Engineer",
        department="Engineering",
        email="aarav.shetty@mwi.in",
        allowed_scopes=frozenset(),
        is_vp=True,
        evaluation_date="2026-11-25",
    )
    assert spoofed_vp.is_authorized_vp is False
    assert can_read({"access_tier": "VP-TIER"}, spoofed_vp) is False
    assert can_read({"access_tier": "SCOPE-GATED", "required_scope": "finance-ledger"}, spoofed_vp) is False
    assert can_read({"access_tier": "UNKNOWN"}, vp_eng) is False
    assert can_read(None, vp_eng) is False


def test_source_specific_slack_email_sql_and_log_policies() -> None:
    vp_part = resolve_employee_access("VP of Partnerships")          # EMP-001
    vp_eng = resolve_employee_access("VP of Engineering")            # EMP-002
    backend_ctx = resolve_employee_access("Backend Engineer")        # EMP-052 (0 scopes)
    mod_ctx = resolve_employee_access("Content Moderator")           # EMP-006 (mod-read, mod-write)
    sre_ctx = resolve_employee_access("On-Call SRE Lead")            # EMP-015 (infra-ssh, prod-sec-admin)
    ap_ctx = resolve_employee_access("Accounts Payable Specialist")  # EMP-007 (finance-ledger, payout-read)

    # 1. Slack private-channel membership enforcement
    mod_ops_msg = {
        "access_tier": "SCOPE-GATED",
        "is_private": True,
        "member_emp_ids": "EMP-006,EMP-016,EMP-054",
        "required_scope": "mod-read, mod-write",
        "scope_match_mode": "ANY",
    }
    trust_safety_msg = {
        "access_tier": "SCOPE-GATED",
        "is_private": True,
        "member_emp_ids": "EMP-052,EMP-002,EMP-016",
        "required_scope": "mod-read, fraud-override",
        "scope_match_mode": "ANY",
    }
    private_no_members = {"access_tier": "BASELINE", "is_private": True, "member_emp_ids": ""}

    assert can_access_slack(mod_ops_msg, mod_ctx) is True
    assert can_access_slack(mod_ops_msg, vp_part) is False
    assert can_access_slack(mod_ops_msg, vp_eng) is False
    assert can_access_slack(trust_safety_msg, backend_ctx) is False
    assert can_access_slack(trust_safety_msg, vp_eng) is True
    assert can_access_slack(trust_safety_msg, vp_part) is False
    assert can_access_slack(private_no_members, vp_eng) is False

    # 2. Email participant, VP read, and attachment/sensitivity restrictions
    ordinary_fin_email = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "finance-ledger",
        "participant_emp_ids": "EMP-040,EMP-052",
    }
    restricted_email = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "fraud-override",
        "participant_emp_ids": "EMP-040,EMP-016",
        "is_restricted": True,
    }
    email_with_restricted_attachment = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "creator-crm",
        "attachment_policy": {
            "access_tier": "SCOPE-GATED",
            "required_scope": "fraud-override",
            "vp_read_allowed": False,
        },
    }

    assert can_access_email(ordinary_fin_email, ap_ctx) is True
    assert can_access_email(ordinary_fin_email, vp_eng) is True
    assert can_access_email(ordinary_fin_email, backend_ctx) is True  # participant
    assert can_access_email(ordinary_fin_email, mod_ctx) is False
    assert can_access_email(restricted_email, vp_eng) is False
    assert can_access_email(email_with_restricted_attachment, vp_part) is False

    # 3. SQLite table-level & column-level policies (independent of ChromaDB)
    assert can_access_sql_table("payouts", vp_eng) is True
    assert can_access_sql_table("payouts", backend_ctx) is False
    assert can_access_sql_table("role_permissions", vp_part) is False
    assert can_access_sql_table("role_permissions", sre_ctx) is True
    assert can_access_sql_table("nonexistent_table", vp_eng) is False

    emp_row = {
        "emp_id": "EMP-052",
        "name": "Aarav Shetty",
        "role": "Backend Engineer",
        "department": "Engineering",
        "email": "aarav.shetty@mwi.in",
        "workstation_ip": "10.42.3.65",
    }
    # Ordinary employee & VP of Partnerships do not get workstation_ip; SRE Lead does
    vp_part_row = filter_sql_row("employees", emp_row, vp_part)
    assert vp_part_row is not None and "workstation_ip" not in vp_part_row
    backend_row = filter_sql_row("employees", emp_row, backend_ctx)
    assert backend_row is not None and "workstation_ip" not in backend_row
    sre_row = filter_sql_row("employees", emp_row, sre_ctx)
    assert sre_row is not None and sre_row["workstation_ip"] == "10.42.3.65"

    # 4. Log policies (independent of ChromaDB)
    ordinary_log = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "payout-read, finance-ledger",
        "scope_match_mode": "ANY",
    }
    secret_log_event = {
        "access_tier": "SCOPE-GATED",
        "required_scope": "prod-sec-admin",
        "contains_credentials": True,
    }
    assert can_access_log(ordinary_log, vp_part) is True
    assert can_access_log(ordinary_log, backend_ctx) is False
    assert can_access_log(secret_log_event, vp_eng) is False
    assert can_access_log(secret_log_event, sre_ctx) is False
