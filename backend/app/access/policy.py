"""Hierarchical three-tier access control, action separation, and source-specific checks."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from app.access.resolver import EmployeeAccessContext
from app.access.role_map import VP_EMPLOYEE_IDS

T = TypeVar("T")

OPERATIONAL_ACTION_SCOPES: frozenset[str] = frozenset(
    {
        "payout-approve",
        "fraud-override",
        "prod-release",
        "prod-sec-admin",
        "repo-write",
        "staging-deploy",
        "comms-publish",
        "onboarding-admin",
        "contract-override-vp",
    }
)

SECRET_SENSITIVITIES: frozenset[str] = frozenset(
    {
        "CREDENTIALS",
        "SECRET",
        "SECRETS",
        "AUTH_TOKEN",
        "SECURITY_KEY",
        "RESTRICTED_CREDENTIALS",
    }
)

RESTRICTED_SENSITIVITIES: frozenset[str] = frozenset(
    {
        "RESTRICTED",
        "RESTRICTED_HR",
        "RESTRICTED_LEGAL",
        "PRIVATE_LEGAL",
        "CONFIDENTIAL_INVESTIGATION",
        "HIGHLY_SENSITIVE",
    }
)


@dataclass(frozen=True)
class SqlColumnPolicy:
    """Column-level read policy for sensitive fields in otherwise readable SQLite tables."""

    required_scopes: frozenset[str]
    scope_match_mode: str = "ANY"
    vp_read_allowed: bool = False
    contains_secrets: bool = False


@dataclass(frozen=True)
class SqlTablePolicy:
    """Table-level and column-level read policy for direct SQLite retrieval."""

    table_name: str
    access_tier: str
    required_scopes: frozenset[str] = frozenset()
    scope_match_mode: str = "ANY"
    vp_read_allowed: bool = True
    is_restricted: bool = False
    restricted_columns: Mapping[str, SqlColumnPolicy] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.restricted_columns is None:
            object.__setattr__(self, "restricted_columns", {})


SQL_TABLE_POLICIES: dict[str, SqlTablePolicy] = {
    "employees": SqlTablePolicy(
        table_name="employees",
        access_tier="BASELINE",
        restricted_columns={
            "workstation_ip": SqlColumnPolicy(
                required_scopes=frozenset({"infra-ssh", "prod-sec-admin", "read-only-audit"}),
                scope_match_mode="ANY",
                vp_read_allowed=False,
            ),
        },
    ),
    "projects": SqlTablePolicy(
        table_name="projects",
        access_tier="BASELINE",
    ),
    "incidents": SqlTablePolicy(
        table_name="incidents",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset(
            {"repo-write", "staging-deploy", "prod-release", "prod-sec-admin", "infra-ssh", "read-only-audit"}
        ),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "creators": SqlTablePolicy(
        table_name="creators",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"creator-crm", "partner-contract", "analytics-read", "payout-read"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "agencies": SqlTablePolicy(
        table_name="agencies",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"creator-crm", "partner-contract", "finance-ledger", "payout-read"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "channel_status": SqlTablePolicy(
        table_name="channel_status",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"mod-read", "mod-write", "fraud-override", "dmca-review"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "dmca_strikes": SqlTablePolicy(
        table_name="dmca_strikes",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"dmca-review", "read-only-audit", "mod-read"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "fraud_overrides": SqlTablePolicy(
        table_name="fraud_overrides",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"fraud-override", "mod-read", "mod-write", "read-only-audit"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "transactions": SqlTablePolicy(
        table_name="transactions",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"finance-ledger", "payout-read", "payout-approve", "analytics-read"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "payouts": SqlTablePolicy(
        table_name="payouts",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"finance-ledger", "payout-read", "payout-approve"}),
        scope_match_mode="ANY",
        vp_read_allowed=True,
    ),
    "role_permissions": SqlTablePolicy(
        table_name="role_permissions",
        access_tier="SCOPE-GATED",
        required_scopes=frozenset({"prod-sec-admin", "read-only-audit"}),
        scope_match_mode="ANY",
        vp_read_allowed=False,
        is_restricted=True,
    ),
}


def _extract_metadata(item: Any) -> Mapping[str, Any] | None:
    """Extract metadata mapping from a Document, retrieval hit dict, or raw metadata dict."""
    if hasattr(item, "metadata") and isinstance(item.metadata, Mapping):
        return item.metadata
    if isinstance(item, Mapping):
        nested = item.get("metadata")
        if isinstance(nested, Mapping):
            return nested
        return item
    return None


def _parse_token_set(raw: Any) -> frozenset[str]:
    """Parse a CSV string or Sequence of strings into a normalized token set."""
    if isinstance(raw, str):
        if not raw.strip():
            return frozenset()
        return frozenset(part.strip() for part in raw.split(",") if part.strip())
    if isinstance(raw, (set, frozenset, list, tuple)):
        return frozenset(str(part).strip() for part in raw if str(part).strip())
    return frozenset()


def _is_verified_vp(context: EmployeeAccessContext) -> bool:
    """Return True only when context belongs to EMP-001 or EMP-002."""
    return bool(context.is_vp and context.emp_id in VP_EMPLOYEE_IDS)


def _is_valid_context(context: EmployeeAccessContext | None) -> bool:
    """Fail closed if EmployeeAccessContext is missing or malformed."""
    return bool(context is not None and isinstance(context.emp_id, str) and context.emp_id.strip())


def _contains_secrets(meta: Mapping[str, Any]) -> bool:
    """Detect credentials, tokens, keys, or secret markers that must never be exposed."""
    if any(
        bool(meta.get(flag))
        for flag in ("contains_secrets", "contains_credentials", "is_secret", "has_credentials")
    ):
        return True
    tier = str(meta.get("access_tier", "")).strip().upper()
    if tier in {"SECRET", "CREDENTIALS"}:
        return True
    sensitivity = str(meta.get("sensitivity", "")).strip().upper()
    return sensitivity in SECRET_SENSITIVITIES


def _has_explicit_restriction(meta: Mapping[str, Any]) -> bool:
    """Return True when metadata explicitly restricts VP cross-department bypass."""
    if _contains_secrets(meta):
        return True
    if bool(meta.get("is_restricted")) or bool(meta.get("explicit_restriction")):
        return True
    if meta.get("vp_read_allowed") is False:
        return True
    sensitivity = str(meta.get("sensitivity", "")).strip().upper()
    return sensitivity in RESTRICTED_SENSITIVITIES


def _scopes_match(
    required_scopes: frozenset[str],
    allowed_scopes: frozenset[str],
    match_mode: str = "ALL",
) -> bool:
    """Evaluate required_scopes against allowed_scopes; fail closed on invalid mode."""
    if not required_scopes:
        return False
    mode = str(match_mode).strip().upper()
    if mode == "ANY":
        return bool(required_scopes & allowed_scopes)
    if mode == "ALL":
        return required_scopes.issubset(allowed_scopes)
    return False


def _evaluate_tier_read(
    meta: Mapping[str, Any],
    context: EmployeeAccessContext,
    *,
    allow_vp_scope_bypass: bool = True,
) -> bool:
    """Core hierarchical three-tier read evaluator shared across sources."""
    if not _is_valid_context(context):
        return False
    if _contains_secrets(meta) or bool(meta.get("explicit_deny")):
        return False

    tier = meta.get("access_tier")
    if tier == "BASELINE":
        return True

    if tier == "VP-TIER":
        return _is_verified_vp(context)

    if tier == "SCOPE-GATED":
        required_scopes = _parse_token_set(meta.get("required_scope"))
        allowed_emp_ids = _parse_token_set(meta.get("allowed_emp_ids"))

        if not required_scopes and not allowed_emp_ids:
            return False

        is_vp = _is_verified_vp(context)
        restricted = _has_explicit_restriction(meta)
        vp_membership_override = bool(meta.get("vp_membership_override")) and not restricted

        if allowed_emp_ids and context.emp_id not in allowed_emp_ids:
            if not (is_vp and vp_membership_override):
                return False

        if not required_scopes:
            # Participant/employee allowlist only (no scope required)
            return True

        match_mode = str(meta.get("scope_match_mode", "ALL")).upper()
        if _scopes_match(required_scopes, context.allowed_scopes, match_mode):
            return True

        # VP Level-1 cross-department READ path (blocked by explicit restrictions)
        if allow_vp_scope_bypass and is_vp and not restricted:
            return True

        return False

    # UNASSIGNED, missing, or unrecognized access_tier: fail closed.
    return False


def can_read(item: Any, context: EmployeeAccessContext) -> bool:
    """Evaluate hierarchical read access for a Document, hit dict, or policy metadata dict."""
    meta = _extract_metadata(item)
    if meta is None:
        return False
    return _evaluate_tier_read(meta, context, allow_vp_scope_bypass=True)


def can_access(item: Any, context: EmployeeAccessContext) -> bool:
    """Backwards-compatible read authorization check (delegates to can_read)."""
    return can_read(item, context)


def can_perform_action(
    required_scope: str | Sequence[str],
    context: EmployeeAccessContext,
    *,
    match_mode: str = "ALL",
    allowed_emp_ids: str | Sequence[str] | None = None,
) -> bool:
    """Evaluate operational/action permissions strictly from active SQLite scopes.

    VP cross-department read access NEVER grants operational action permissions.
    """
    if not _is_valid_context(context):
        return False

    required_scopes = _parse_token_set(required_scope)
    if not required_scopes:
        return False

    emp_allowlist = _parse_token_set(allowed_emp_ids) if allowed_emp_ids is not None else frozenset()
    if emp_allowlist and context.emp_id not in emp_allowlist:
        return False

    return _scopes_match(required_scopes, context.allowed_scopes, match_mode)


def filter_authorized_items(
    items: Sequence[T],
    context: EmployeeAccessContext,
) -> list[T]:
    """Return only items authorized for read access under EmployeeAccessContext."""
    return [item for item in items if can_read(item, context)]


def can_access_email(email_item: Any, context: EmployeeAccessContext) -> bool:
    """Enforce email participant, departmental scope, VP read, and sensitivity/attachment rules."""
    meta = _extract_metadata(email_item)
    if meta is None or not _is_valid_context(context):
        return False
    if _contains_secrets(meta) or bool(meta.get("explicit_deny")):
        return False

    # Enforce attachment-specific restrictions independently if present.
    attachment_meta = meta.get("attachment_policy")
    if isinstance(attachment_meta, Mapping) and not _evaluate_tier_read(attachment_meta, context):
        return False

    if _evaluate_tier_read(meta, context, allow_vp_scope_bypass=True):
        return True

    # Participant visibility (sender/recipient/CC) when not blocked by explicit restriction/allowlist.
    if meta.get("access_tier") == "SCOPE-GATED" and not _has_explicit_restriction(meta):
        allowed_emp_ids = _parse_token_set(meta.get("allowed_emp_ids"))
        if allowed_emp_ids and context.emp_id not in allowed_emp_ids:
            return False
        participant_emp_ids = _parse_token_set(meta.get("participant_emp_ids"))
        if participant_emp_ids and context.emp_id in participant_emp_ids:
            return bool(meta.get("allow_participant_read", True))

    return False


def can_access_slack(slack_item: Any, context: EmployeeAccessContext) -> bool:
    """Enforce Slack private-channel membership and per-message/channel tier policies."""
    meta = _extract_metadata(slack_item)
    if meta is None or not _is_valid_context(context):
        return False
    if _contains_secrets(meta) or bool(meta.get("explicit_deny")):
        return False

    if bool(meta.get("is_private")):
        members = _parse_token_set(meta.get("member_emp_ids")) or _parse_token_set(
            meta.get("allowed_emp_ids")
        )
        if not members:
            return False
        is_member = context.emp_id in members
        vp_override = (
            bool(meta.get("vp_membership_override"))
            and _is_verified_vp(context)
            and not _has_explicit_restriction(meta)
        )
        if not (is_member or vp_override):
            return False

    return _evaluate_tier_read(meta, context, allow_vp_scope_bypass=True)


def can_access_sql_table(
    table_name: str,
    context: EmployeeAccessContext,
    *,
    table_policies: Mapping[str, SqlTablePolicy] = SQL_TABLE_POLICIES,
) -> bool:
    """Pre-retrieval SQLite table read authorization (independent of ChromaDB)."""
    policy = table_policies.get(table_name)
    if policy is None:
        return False
    meta: dict[str, Any] = {
        "access_tier": policy.access_tier,
        "required_scope": sorted(policy.required_scopes),
        "scope_match_mode": policy.scope_match_mode,
        "vp_read_allowed": policy.vp_read_allowed,
        "is_restricted": policy.is_restricted,
    }
    return _evaluate_tier_read(meta, context, allow_vp_scope_bypass=policy.vp_read_allowed)


def filter_sql_row(
    table_name: str,
    row: Mapping[str, Any],
    context: EmployeeAccessContext,
    *,
    table_policies: Mapping[str, SqlTablePolicy] = SQL_TABLE_POLICIES,
) -> dict[str, Any] | None:
    """Authorize a SQLite table row and redact restricted columns the caller cannot read."""
    if not can_access_sql_table(table_name, context, table_policies=table_policies):
        return None
    policy = table_policies[table_name]
    if not policy.restricted_columns:
        return dict(row)

    filtered: dict[str, Any] = {}
    for col, value in row.items():
        col_policy = policy.restricted_columns.get(col)
        if col_policy is None:
            filtered[col] = value
            continue
        col_meta: dict[str, Any] = {
            "access_tier": "SCOPE-GATED",
            "required_scope": sorted(col_policy.required_scopes),
            "scope_match_mode": col_policy.scope_match_mode,
            "vp_read_allowed": col_policy.vp_read_allowed,
            "is_restricted": not col_policy.vp_read_allowed,
            "contains_secrets": col_policy.contains_secrets,
        }
        if _evaluate_tier_read(col_meta, context, allow_vp_scope_bypass=col_policy.vp_read_allowed):
            filtered[col] = value
    return filtered


def can_access_log(log_item: Any, context: EmployeeAccessContext) -> bool:
    """Authorize operational log file/record reads independently of ChromaDB."""
    meta = _extract_metadata(log_item)
    if meta is None:
        return False
    return _evaluate_tier_read(meta, context, allow_vp_scope_bypass=True)
