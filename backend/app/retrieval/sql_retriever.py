"""Constrained, read-only, permission-gated SQLite retrieval templates."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from app.access import (
    SQL_TABLE_POLICIES,
    EmployeeAccessContext,
    can_access_sql_table,
    filter_sql_row,
)
from app.config import settings
from app.retrieval.models import RetrievedItem
from app.retrieval.query_analyzer import AnalyzedQuery

TABLE_PRIMARY_KEYS: dict[str, str] = {
    "agencies": "agency_id",
    "channel_status": "creator_id",
    "creators": "creator_id",
    "dmca_strikes": "strike_id",
    "employees": "emp_id",
    "fraud_overrides": "override_id",
    "incidents": "incident_id",
    "payouts": "payout_id",
    "projects": "project_id",
    "role_permissions": "perm_id",
    "transactions": "txn_id",
}


class SqlRetriever:
    """Executes pre-authorized, parameterized read-only SQLite query templates."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or settings.db_path

    def _connect_readonly(self) -> sqlite3.Connection:
        resolved = self.db_path.resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"SQLite database not found: {resolved}")
        conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        return conn

    def retrieve(
        self,
        analyzed: AnalyzedQuery,
        context: EmployeeAccessContext,
        *,
        limit: int = settings.sql_final_k,
        per_table_limit: int = settings.sql_final_k,
    ) -> list[RetrievedItem]:
        """Run constrained SQL templates only for tables authorized for context."""
        if not analyzed.sql_intents or limit <= 0:
            return []

        # Pre-retrieval enforcement: skip any unauthorized table before opening SQL queries.
        allowed_tables = [
            table
            for table in analyzed.sql_intents
            if table in TABLE_PRIMARY_KEYS and can_access_sql_table(table, context)
        ]
        if not allowed_tables:
            return []

        items: list[RetrievedItem] = []
        with self._connect_readonly() as conn:
            for table in allowed_tables:
                query_specs = self._build_queries_for_table(
                    table,
                    analyzed,
                    per_table_limit=per_table_limit,
                )
                seen_pks: set[str] = set()
                for sql, params, score in query_specs:
                    rows = conn.execute(sql, params).fetchall()
                    for row in rows:
                        row_dict = dict(row)
                        pk_col = TABLE_PRIMARY_KEYS[table]
                        pk_val = str(row_dict.get(pk_col, ""))
                        if not pk_val or pk_val in seen_pks:
                            continue
                        seen_pks.add(pk_val)

                        filtered = filter_sql_row(table, row_dict, context)
                        if filtered is None:
                            continue

                        policy = SQL_TABLE_POLICIES[table]
                        formatted = ", ".join(f"{k}={v}" for k, v in filtered.items())
                        items.append(
                            RetrievedItem(
                                item_id=f"sql:{table}:{pk_val}",
                                branch="sql",
                                source_type="sql",
                                source_id=f"{table}:{pk_val}",
                                title=f"{table} · {pk_val}",
                                citation_tag=f"[SQL: {table}:{pk_val}]",
                                content=f"[SQL: {table}:{pk_val}] {formatted}",
                                score=score,
                                metadata={
                                    "table_name": table,
                                    "primary_key": pk_val,
                                    "access_tier": policy.access_tier,
                                    "required_scope": ", ".join(sorted(policy.required_scopes)),
                                    "scope_match_mode": policy.scope_match_mode,
                                    "vp_read_allowed": policy.vp_read_allowed,
                                    "is_restricted": policy.is_restricted,
                                },
                            )
                        )
                        if len(seen_pks) >= per_table_limit:
                            break

        items.sort(key=lambda item: item.score, reverse=True)
        return items[:limit]

    def _build_queries_for_table(
        self,
        table: str,
        analyzed: AnalyzedQuery,
        *,
        per_table_limit: int,
    ) -> list[tuple[str, tuple[Any, ...], float]]:
        specs: list[tuple[str, tuple[Any, ...], float]] = []
        emp_ids = analyzed.entity_ids.get("emp_ids", ())
        creator_ids = analyzed.entity_ids.get("creator_ids", ())
        agency_ids = analyzed.entity_ids.get("agency_ids", ())
        names = analyzed.name_candidates
        lowered = analyzed.raw_question.lower()

        if table == "employees":
            for eid in emp_ids:
                specs.append(("SELECT * FROM employees WHERE emp_id = ? LIMIT 1", (eid,), 0.99))
            for name in names:
                like = f"%{name.lower()}%"
                specs.append(
                    (
                        "SELECT * FROM employees WHERE LOWER(name) LIKE ? OR LOWER(role) LIKE ? LIMIT ?",
                        (like, like, per_table_limit),
                        0.90,
                    )
                )
            if not specs:
                for kw in analyzed.keywords[:3]:
                    like = f"%{kw}%"
                    specs.append(
                        (
                            "SELECT * FROM employees WHERE LOWER(role) LIKE ? OR LOWER(department) LIKE ? LIMIT ?",
                            (like, like, per_table_limit),
                            0.72,
                        )
                    )

        elif table == "projects":
            for pid in analyzed.entity_ids.get("project_ids", ()):
                specs.append(("SELECT * FROM projects WHERE project_id = ? LIMIT 1", (pid,), 0.99))
            for eid in emp_ids:
                specs.append(
                    ("SELECT * FROM projects WHERE lead_emp_id = ? LIMIT ?", (eid, per_table_limit), 0.90)
                )
            for name in names:
                specs.append(
                    (
                        "SELECT * FROM projects WHERE LOWER(name) LIKE ? LIMIT ?",
                        (f"%{name.lower()}%", per_table_limit),
                        0.82,
                    )
                )
            if not specs:
                specs.append(
                    ("SELECT * FROM projects ORDER BY target_date DESC LIMIT ?", (per_table_limit,), 0.65)
                )

        elif table == "incidents":
            for iid in analyzed.entity_ids.get("incident_ids", ()):
                specs.append(("SELECT * FROM incidents WHERE incident_id = ? LIMIT 1", (iid,), 0.99))
            for eid in emp_ids:
                specs.append(
                    ("SELECT * FROM incidents WHERE owner_id = ? LIMIT ?", (eid, per_table_limit), 0.88)
                )
            if "sev-1" in lowered:
                specs.append(
                    ("SELECT * FROM incidents WHERE severity = 'SEV-1' ORDER BY detected_at DESC LIMIT ?", (per_table_limit,), 0.86)
                )
            elif "sev-2" in lowered:
                specs.append(
                    ("SELECT * FROM incidents WHERE severity = 'SEV-2' ORDER BY detected_at DESC LIMIT ?", (per_table_limit,), 0.86)
                )
            if not specs:
                specs.append(
                    ("SELECT * FROM incidents ORDER BY detected_at DESC LIMIT ?", (per_table_limit,), 0.68)
                )

        elif table == "creators":
            for cid in creator_ids:
                specs.append(("SELECT * FROM creators WHERE creator_id = ? LIMIT 1", (cid,), 0.99))
            for aid in agency_ids:
                specs.append(
                    ("SELECT * FROM creators WHERE agency_id = ? ORDER BY watch_hours_q3 DESC LIMIT ?", (aid, per_table_limit), 0.90)
                )
            for name in names:
                specs.append(
                    ("SELECT * FROM creators WHERE LOWER(handle) LIKE ? LIMIT ?", (f"%{name.lower()}%", per_table_limit), 0.92)
                )
            if not specs and ("ad split" in lowered or "ad_split" in lowered or "80" in lowered or "70" in lowered):
                specs.append(
                    ("SELECT * FROM creators WHERE ad_split_pct > 70 ORDER BY watch_hours_q3 DESC LIMIT ?", (per_table_limit,), 0.82)
                )
            elif not specs:
                specs.append(
                    ("SELECT * FROM creators ORDER BY watch_hours_q3 DESC LIMIT ?", (per_table_limit,), 0.62)
                )

        elif table == "agencies":
            for aid in agency_ids:
                specs.append(("SELECT * FROM agencies WHERE agency_id = ? LIMIT 1", (aid,), 0.99))
            for name in names:
                specs.append(
                    ("SELECT * FROM agencies WHERE LOWER(name) LIKE ? LIMIT ?", (f"%{name.lower()}%", per_table_limit), 0.92)
                )
            if not specs:
                specs.append(
                    ("SELECT * FROM agencies ORDER BY commission_pct DESC LIMIT ?", (per_table_limit,), 0.64)
                )

        elif table == "channel_status":
            for cid in creator_ids:
                specs.append(("SELECT * FROM channel_status WHERE creator_id = ? LIMIT 1", (cid,), 0.98))
            if not specs and ("throttle" in lowered or "discovery" in lowered):
                specs.append(
                    ("SELECT * FROM channel_status WHERE discovery_throttle_flag = 1 ORDER BY updated_at DESC LIMIT ?", (per_table_limit,), 0.88)
                )
            elif not specs and "strike" in lowered:
                specs.append(
                    ("SELECT * FROM channel_status WHERE strike_count > 0 ORDER BY strike_count DESC LIMIT ?", (per_table_limit,), 0.80)
                )

        elif table == "dmca_strikes":
            for sid in analyzed.entity_ids.get("strike_ids", ()):
                specs.append(("SELECT * FROM dmca_strikes WHERE strike_id = ? LIMIT 1", (sid,), 0.99))
            for cid in creator_ids:
                specs.append(
                    ("SELECT * FROM dmca_strikes WHERE creator_id = ? ORDER BY issued_at DESC LIMIT ?", (cid, per_table_limit), 0.95)
                )
            if not specs and "active" in lowered:
                specs.append(
                    ("SELECT * FROM dmca_strikes WHERE status = 'ACTIVE' ORDER BY issued_at DESC LIMIT ?", (per_table_limit,), 0.82)
                )
            elif not specs:
                specs.append(
                    ("SELECT * FROM dmca_strikes ORDER BY issued_at DESC LIMIT ?", (per_table_limit,), 0.70)
                )

        elif table == "fraud_overrides":
            for oid in analyzed.entity_ids.get("override_ids", ()):
                specs.append(("SELECT * FROM fraud_overrides WHERE override_id = ? LIMIT 1", (oid,), 0.99))
            for cid in creator_ids:
                specs.append(
                    ("SELECT * FROM fraud_overrides WHERE creator_id = ? ORDER BY created_at DESC LIMIT ?", (cid, per_table_limit), 0.94)
                )
            for eid in emp_ids:
                specs.append(
                    ("SELECT * FROM fraud_overrides WHERE analyst_id = ? ORDER BY created_at DESC LIMIT ?", (eid, per_table_limit), 0.90)
                )
            if not specs:
                specs.append(
                    ("SELECT * FROM fraud_overrides ORDER BY created_at DESC LIMIT ?", (per_table_limit,), 0.72)
                )

        elif table == "payouts":
            for pid in analyzed.entity_ids.get("payout_ids", ()):
                specs.append(("SELECT * FROM payouts WHERE payout_id = ? LIMIT 1", (pid,), 0.99))
            for cid in creator_ids:
                specs.append(
                    ("SELECT * FROM payouts WHERE creator_id = ? ORDER BY paid_at DESC LIMIT ?", (cid, per_table_limit), 0.95)
                )
            for eid in emp_ids:
                specs.append(
                    ("SELECT * FROM payouts WHERE approved_by = ? ORDER BY paid_at DESC LIMIT ?", (eid, per_table_limit), 0.88)
                )
            if not specs:
                for status_val in ("FROZEN", "PENDING", "PAID"):
                    if status_val.lower() in lowered:
                        specs.append(
                            (
                                "SELECT * FROM payouts WHERE status = ? ORDER BY gross_inr DESC LIMIT ?",
                                (status_val, per_table_limit),
                                0.84,
                            )
                        )
            if not specs:
                specs.append(
                    ("SELECT * FROM payouts ORDER BY gross_inr DESC LIMIT ?", (per_table_limit,), 0.70)
                )

        elif table == "transactions":
            for tid in analyzed.entity_ids.get("txn_ids", ()):
                specs.append(("SELECT * FROM transactions WHERE txn_id = ? LIMIT 1", (tid,), 0.99))
            for cid in creator_ids:
                specs.append(
                    ("SELECT * FROM transactions WHERE creator_id = ? ORDER BY created_at DESC LIMIT ?", (cid, per_table_limit), 0.92)
                )
            for vid in analyzed.entity_ids.get("viewer_ids", ()):
                specs.append(
                    ("SELECT * FROM transactions WHERE viewer_id = ? ORDER BY created_at DESC LIMIT ?", (vid, per_table_limit), 0.92)
                )
            if not specs and ("super crown" in lowered or "super-crown" in lowered):
                specs.append(
                    ("SELECT * FROM transactions WHERE item_type = 'SUPER_CROWN' ORDER BY amount_inr DESC LIMIT ?", (per_table_limit,), 0.80)
                )
            elif not specs and "gems" in lowered:
                specs.append(
                    ("SELECT * FROM transactions WHERE item_type = 'MWI_GEMS' ORDER BY created_at DESC LIMIT ?", (per_table_limit,), 0.76)
                )
            elif not specs:
                specs.append(
                    ("SELECT * FROM transactions ORDER BY amount_inr DESC LIMIT ?", (per_table_limit,), 0.62)
                )

        elif table == "role_permissions":
            for eid in emp_ids:
                specs.append(
                    ("SELECT * FROM role_permissions WHERE emp_id = ? LIMIT ?", (eid, per_table_limit), 0.96)
                )
            if not specs and "revoked" in lowered:
                specs.append(
                    ("SELECT * FROM role_permissions WHERE revoked_at IS NOT NULL LIMIT ?", (per_table_limit,), 0.85)
                )
            elif not specs:
                specs.append(("SELECT * FROM role_permissions LIMIT ?", (per_table_limit,), 0.65))

        return specs
