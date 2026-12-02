"""Three-tier fail-closed access enforcement for retrieved evidence and source items."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, TypeVar

from app.access.resolver import EmployeeAccessContext
from app.access.role_map import VP_EMPLOYEE_IDS

T = TypeVar("T")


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


def _parse_csv_set(raw: Any) -> frozenset[str]:
    """Parse a comma-separated metadata string into a stripped set of tokens."""
    if not isinstance(raw, str) or not raw.strip():
        return frozenset()
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def can_access(item: Any, context: EmployeeAccessContext) -> bool:
    """Enforce BASELINE, SCOPE-GATED, and VP-TIER access; fail closed on unknown metadata."""
    meta = _extract_metadata(item)
    if meta is None:
        return False

    tier = meta.get("access_tier")
    if tier == "BASELINE":
        return True

    if tier == "VP-TIER":
        return context.is_vp and context.emp_id in VP_EMPLOYEE_IDS

    if tier == "SCOPE-GATED":
        required_scope_raw = meta.get("required_scope")
        required_scopes = _parse_csv_set(required_scope_raw)
        allowed_emp_ids = _parse_csv_set(meta.get("allowed_emp_ids"))

        if not required_scopes and not allowed_emp_ids:
            return False

        match_mode = str(meta.get("scope_match_mode", "ALL")).upper()
        if required_scopes:
            if match_mode == "ANY":
                scope_ok = bool(required_scopes & context.allowed_scopes)
            else:
                scope_ok = required_scopes.issubset(context.allowed_scopes)
            if not scope_ok:
                return False

        if allowed_emp_ids and context.emp_id not in allowed_emp_ids:
            return False

        return True

    # UNASSIGNED, missing, or unrecognized access_tier: fail closed.
    return False


def filter_authorized_items(
    items: Sequence[T],
    context: EmployeeAccessContext,
) -> list[T]:
    """Return only items authorized for the resolved EmployeeAccessContext."""
    return [item for item in items if can_access(item, context)]
