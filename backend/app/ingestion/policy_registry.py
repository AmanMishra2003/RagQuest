"""Centralized fail-closed access-policy registry for documents, emails, and Slack."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import settings


@dataclass(frozen=True)
class SourceAccessPolicy:
    """Normalized access-policy metadata applied to ingested ChromaDB chunks."""

    access_tier: str
    required_scope: str = ""
    scope_match_mode: str = "ANY"
    allowed_emp_ids: str = ""
    member_emp_ids: str = ""
    is_restricted: bool = False
    vp_read_allowed: bool = True
    contains_secrets: bool = False
    sensitivity: str = ""


def _scope_policy(
    *scopes: str,
    match_mode: str = "ANY",
    is_restricted: bool = False,
    vp_read_allowed: bool = True,
    sensitivity: str = "",
) -> SourceAccessPolicy:
    return SourceAccessPolicy(
        access_tier="SCOPE-GATED",
        required_scope=", ".join(scopes),
        scope_match_mode=match_mode,
        is_restricted=is_restricted,
        vp_read_allowed=vp_read_allowed,
        sensitivity=sensitivity,
    )


BASELINE_POLICY = SourceAccessPolicy(access_tier="BASELINE", scope_match_mode="")

# Authoritative mapping for all 30 files in backend/mwi_dataset-main/documents
DOCUMENT_POLICIES: dict[str, SourceAccessPolicy] = {
    # BASELINE (company-wide handbooks, town halls, public governance, glossary, directory)
    "Employee_Handbook_2026.pdf": BASELINE_POLICY,
    "Q1_2026_Town_Hall_Minutes.pdf": BASELINE_POLICY,
    "Q2_2026_Town_Hall_Minutes.pdf": BASELINE_POLICY,
    "Community_Guidelines_and_Transparency_Report.pdf": BASELINE_POLICY,
    "internal_glossary_and_acronyms.md": BASELINE_POLICY,
    "support_escalation_contacts.txt": BASELINE_POLICY,
    # Finance & Monetization
    "Q3_2026_Financial_Summary.pdf": _scope_policy("finance-ledger", "payout-read"),
    "Payment_Gateway_Integration_Spec.pdf": _scope_policy(
        "finance-ledger", "payout-read", "payout-approve", "prod-release", "repo-write"
    ),
    "MWI_Creator_Monetization_Policy_v4.pdf": _scope_policy(
        "finance-ledger", "payout-read", "partner-contract", "creator-crm"
    ),
    "Virtual_Currency_Economy_Design.pdf": _scope_policy(
        "analytics-read", "feature-flags-read", "finance-ledger", "payout-read"
    ),
    # Legal, Compliance & Trust & Safety
    "Copyright_and_DMCA_Compliance_SOP.pdf": _scope_policy(
        "dmca-review", "read-only-audit", "mod-write"
    ),
    "Data_Retention_and_Audit_Logging_Policy.pdf": _scope_policy(
        "read-only-audit", "dmca-review", "prod-sec-admin"
    ),
    "Trust_and_Safety_Anti_Fraud_Policy.pdf": _scope_policy(
        "fraud-override", "mod-read", "mod-write", "read-only-audit"
    ),
    "Moderation_Team_Shift_Schedule_Nov2026.pdf": _scope_policy("mod-read", "mod-write"),
    # Engineering, Security & Infrastructure
    "Cloud_Configuration_Standard.pdf": _scope_policy(
        "prod-sec-admin", "infra-ssh", "staging-deploy", "read-only-audit"
    ),
    "Data_Breach_Response_Playbook.pdf": _scope_policy(
        "prod-sec-admin", "read-only-audit", "infra-ssh", "dmca-review", "comms-publish"
    ),
    "Information_Security_Onboarding_Guide.pdf": _scope_policy(
        "repo-write", "staging-deploy", "infra-ssh", "prod-sec-admin", "read-only-audit"
    ),
    "MWI_RTMP_Ingest_Architecture_v2.pdf": _scope_policy(
        "repo-write", "staging-deploy", "infra-ssh", "prod-release"
    ),
    "WebRTC_Low_Latency_SDK_Overview.pdf": _scope_policy(
        "repo-write", "staging-deploy", "analytics-read", "partner-contract"
    ),
    "Incident_Postmortem_2026_008_CDN.pdf": _scope_policy(
        "repo-write", "staging-deploy", "infra-ssh", "prod-release", "prod-sec-admin", "read-only-audit"
    ),
    "Incident_Postmortem_2026_012_Chat.pdf": _scope_policy(
        "repo-write", "staging-deploy", "infra-ssh", "prod-release", "prod-sec-admin", "read-only-audit"
    ),
    "release_checklist_q4_2026.md": _scope_policy(
        "repo-write", "staging-deploy", "prod-release", "prod-sec-admin"
    ),
    "sre_oncall_runbook.md": _scope_policy(
        "infra-ssh", "prod-sec-admin", "staging-deploy", "read-only-audit"
    ),
    "changelog_transcoder_v4.txt": _scope_policy(
        "repo-write", "staging-deploy", "prod-release", "infra-ssh"
    ),
    "Vendor_SLA_Cloud_Hosting.docx": _scope_policy(
        "infra-ssh", "prod-sec-admin", "finance-ledger", "read-only-audit"
    ),
    # Partnerships & Communications
    "Creator_Onboarding_Checklist.docx": _scope_policy("creator-crm", "partner-contract"),
    "Diwali_Festive_Promo_Campaign_Brief.pdf": _scope_policy(
        "creator-crm", "partner-contract", "comms-publish", "pr-inbox"
    ),
    "Partner_Contract_Guidelines.docx": _scope_policy(
        "partner-contract", "contract-override-vp", "dmca-review"
    ),
    "Talent_Agency_Partnership_Agreement_Template.docx": _scope_policy(
        "partner-contract", "creator-crm", "dmca-review"
    ),
    "PR_Crisis_Communication_Template.docx": _scope_policy(
        "comms-publish", "pr-inbox", "dmca-review"
    ),
}

# Authoritative mapping for all 40 email threads in emails.json (plus attachments)
EMAIL_THREAD_POLICIES: dict[str, SourceAccessPolicy] = {
    # All-hands announcements
    "THR-0002": BASELINE_POLICY,
    "THR-0011": BASELINE_POLICY,
    "THR-0033": BASELINE_POLICY,
    # Partnerships & Creator Operations
    "THR-0001": _scope_policy("creator-crm", "partner-contract"),
    "THR-0008": _scope_policy("creator-crm", "partner-contract"),
    "THR-0009": _scope_policy("creator-crm", "partner-contract"),
    "THR-0024": _scope_policy("creator-crm", "partner-contract", "analytics-read"),
    "THR-0036": _scope_policy("creator-crm", "partner-contract"),
    "THR-0037": _scope_policy("creator-crm", "partner-contract"),
    # Finance, Payouts & Vendor Settlements
    "THR-0004": _scope_policy("finance-ledger", "payout-read", "payout-approve", "partner-contract"),
    "THR-0007": _scope_policy("finance-ledger", "payout-read", "payout-approve", "prod-release"),
    "THR-0010": _scope_policy("finance-ledger", "payout-read", "dmca-review"),
    "THR-0012": _scope_policy("finance-ledger", "payout-read", "infra-ssh"),
    "THR-0030": _scope_policy("finance-ledger", "payout-read", "partner-contract"),
    "THR-0032": _scope_policy("finance-ledger", "payout-read", "infra-ssh"),
    "THR-0039": _scope_policy("finance-ledger", "payout-read"),
    # Engineering, Security & Incidents
    "THR-0003": _scope_policy("infra-ssh", "prod-sec-admin", "staging-deploy", "read-only-audit"),
    "THR-0013": _scope_policy("infra-ssh", "prod-sec-admin", "staging-deploy", "prod-release", "read-only-audit"),
    "THR-0014": _scope_policy("repo-write", "staging-deploy", "prod-release", "analytics-read"),
    "THR-0015": _scope_policy(
        "prod-sec-admin", "infra-ssh", "staging-deploy", "prod-release", "dmca-review", "comms-publish"
    ),
    "THR-0017": _scope_policy("infra-ssh", "prod-sec-admin", "staging-deploy", "prod-release"),
    "THR-0018": _scope_policy("repo-write", "staging-deploy", "prod-release", "infra-ssh"),
    "THR-0023": _scope_policy("infra-ssh", "prod-sec-admin", "read-only-audit"),
    "THR-0029": _scope_policy("infra-ssh", "prod-sec-admin", "staging-deploy", "prod-release"),
    "THR-0038": _scope_policy("repo-write", "staging-deploy", "analytics-read"),
    "THR-0040": _scope_policy("infra-ssh", "prod-sec-admin", "staging-deploy", "mod-read", "comms-publish"),
    # Product & Communications
    "THR-0005": _scope_policy("analytics-read", "finance-ledger", "prod-release", "repo-write"),
    "THR-0027": _scope_policy("comms-publish", "pr-inbox", "dmca-review"),
    "THR-0035": _scope_policy("analytics-read", "feature-flags-read", "repo-write"),
    # Legal, DMCA & Compliance
    "THR-0006": _scope_policy("dmca-review", "read-only-audit", "mod-write"),
    "THR-0020": _scope_policy("dmca-review", "mod-read", "mod-write", "repo-write"),
    "THR-0034": _scope_policy("dmca-review", "read-only-audit"),
    # Trust & Safety, Moderation & Fraud Investigations
    "THR-0016": _scope_policy("creator-crm", "partner-contract", "mod-read", "fraud-override"),
    "THR-0019": _scope_policy("fraud-override", "creator-crm", "partner-contract"),
    "THR-0021": _scope_policy("fraud-override", "finance-ledger", "payout-read", "payout-approve"),
    "THR-0022": _scope_policy("fraud-override", "dmca-review", "finance-ledger", "read-only-audit"),
    "THR-0025": _scope_policy("comms-publish", "pr-inbox", "mod-read", "mod-write", "prod-sec-admin"),
    "THR-0026": _scope_policy("read-only-audit", "dmca-review", "prod-sec-admin", "comms-publish"),
    "THR-0028": _scope_policy("mod-read", "mod-write"),
    "THR-0031": _scope_policy("mod-read", "mod-write", "fraud-override"),
}

# Corporate alias responders defined in documents/support_escalation_contacts.txt
EMAIL_ALIAS_EMP_IDS: dict[str, tuple[str, ...]] = {
    "dmca@mwi.in": ("EMP-010", "EMP-030", "EMP-050"),
    "pr@mwi.in": ("EMP-125", "EMP-028"),
    "creators-support@mwi.in": ("EMP-018", "EMP-038", "EMP-125"),
    "eng-release@mwi.in": ("EMP-022", "EMP-015", "EMP-087"),
    "finance-ap@mwi.in": ("EMP-040", "EMP-007", "EMP-027"),
}

# Authoritative mapping for all 7 Slack channels in slack/channels.json
SLACK_CHANNEL_POLICIES: dict[str, SourceAccessPolicy] = {
    "CH-01": BASELINE_POLICY,  # #general (public, all 60 employees)
    "CH-02": _scope_policy(
        "infra-ssh", "prod-sec-admin", "staging-deploy", "prod-release", "read-only-audit"
    ),  # #infra-alerts
    "CH-03": _scope_policy(
        "repo-write", "staging-deploy", "prod-release", "infra-ssh", "analytics-read", "feature-flags-read"
    ),  # #eng-staging
    "CH-04": _scope_policy(
        "mod-read",
        "mod-write",
        "fraud-override",
        "dmca-review",
        "finance-ledger",
        "payout-read",
        "read-only-audit",
    ),  # #trust-and-safety (is_private=True; member_emp_ids enforced too)
    "CH-05": _scope_policy("mod-read", "mod-write", "fraud-override", "dmca-review"),  # #mod-ops (is_private=True)
    "CH-06": _scope_policy(
        "creator-crm", "partner-contract", "contract-override-vp", "comms-publish", "pr-inbox", "finance-ledger", "payout-read"
    ),  # #creator-partnerships
    "CH-07": _scope_policy(
        "infra-ssh",
        "prod-sec-admin",
        "staging-deploy",
        "prod-release",
        "repo-write",
        "read-only-audit",
        "dmca-review",
        "comms-publish",
        "mod-write",
        "fraud-override",
        "finance-ledger",
    ),  # #incident-response (is_private=True; member_emp_ids enforced)
}


def policy_to_metadata_kwargs(policy: SourceAccessPolicy) -> dict[str, Any]:
    """Convert a SourceAccessPolicy into keyword arguments for build_chunk_metadata."""
    return {
        "access_tier": policy.access_tier,
        "required_scope": policy.required_scope,
        "scope_match_mode": policy.scope_match_mode,
        "allowed_emp_ids": policy.allowed_emp_ids,
        "member_emp_ids": policy.member_emp_ids,
        "is_restricted": policy.is_restricted,
        "vp_read_allowed": policy.vp_read_allowed,
        "contains_secrets": policy.contains_secrets,
        "sensitivity": policy.sensitivity,
    }


def get_document_policy(filename: str) -> SourceAccessPolicy:
    """Return the approved SourceAccessPolicy for a document filename, or fail closed."""
    return DOCUMENT_POLICIES.get(
        filename,
        SourceAccessPolicy(access_tier=settings.unassigned_access_tier, scope_match_mode=""),
    )


def get_email_policy(thread_id: str) -> SourceAccessPolicy:
    """Return the approved SourceAccessPolicy for an email thread_id, or fail closed."""
    return EMAIL_THREAD_POLICIES.get(
        thread_id,
        SourceAccessPolicy(access_tier=settings.unassigned_access_tier, scope_match_mode=""),
    )


def get_slack_channel_policy(
    channel_id: str,
    *,
    member_emp_ids: str = "",
) -> SourceAccessPolicy:
    """Return the approved SourceAccessPolicy for a Slack channel with member_emp_ids."""
    base = SLACK_CHANNEL_POLICIES.get(channel_id)
    if base is None:
        return SourceAccessPolicy(
            access_tier=settings.unassigned_access_tier,
            scope_match_mode="",
            member_emp_ids=member_emp_ids,
        )
    return SourceAccessPolicy(
        access_tier=base.access_tier,
        required_scope=base.required_scope,
        scope_match_mode=base.scope_match_mode,
        allowed_emp_ids=base.allowed_emp_ids,
        member_emp_ids=member_emp_ids,
        is_restricted=base.is_restricted,
        vp_read_allowed=base.vp_read_allowed,
        contains_secrets=base.contains_secrets,
        sensitivity=base.sensitivity,
    )


def load_employee_email_map(db_path: Path | None = None) -> dict[str, str]:
    """Load lowercase email -> emp_id mapping from SQLite in read-only mode."""
    target_db = (db_path or settings.db_path).resolve()
    if not target_db.exists():
        return {}
    with sqlite3.connect(f"file:{target_db}?mode=ro", uri=True) as conn:
        rows = conn.execute("SELECT email, emp_id FROM employees").fetchall()
    return {str(email).strip().lower(): str(emp_id).strip() for email, emp_id in rows if email and emp_id}


def resolve_email_participant_emp_ids(
    record: dict[str, Any],
    email_to_emp_id: dict[str, str],
) -> str:
    """Resolve sender, recipients, cc, and corporate aliases into comma-separated emp_ids."""
    addresses = [
        record.get("sender", ""),
        *(record.get("recipients") or []),
        *(record.get("cc") or []),
    ]
    emp_ids: set[str] = set()
    for raw in addresses:
        addr = str(raw).strip().lower()
        if not addr:
            continue
        if addr in email_to_emp_id:
            emp_ids.add(email_to_emp_id[addr])
        if addr in EMAIL_ALIAS_EMP_IDS:
            emp_ids.update(EMAIL_ALIAS_EMP_IDS[addr])
    return ",".join(sorted(emp_ids))
