"""SQLite-backed employee verification and active permission-scope resolution."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.access.role_map import VP_EMPLOYEE_IDS, get_role_profile
from app.config import settings


class EmployeeResolutionError(LookupError):
    """Raised when a mapped employee cannot be verified in SQLite."""


@dataclass(frozen=True)
class EmployeeAccessContext:
    """Verified employee identity and active permissions at the evaluation date."""

    emp_id: str
    name: str
    role: str
    department: str
    email: str
    allowed_scopes: frozenset[str]
    is_vp: bool
    evaluation_date: str

    @property
    def is_authorized_vp(self) -> bool:
        """Return True only for verified Level-1 VP employee identities."""
        return self.is_vp and self.emp_id in VP_EMPLOYEE_IDS


def _normalize_eval_cutoff(evaluation_date: str) -> str:
    """Convert YYYY-MM-DD evaluation_date into an inclusive UTC end-of-day cutoff."""
    cleaned = evaluation_date.strip()
    if not cleaned:
        raise ValueError("evaluation_date must not be empty")
    if "T" in cleaned:
        return cleaned
    return f"{cleaned}T23:59:59Z"


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    """Open the SQLite enterprise database strictly in read-only mode."""
    resolved = db_path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")
    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def resolve_employee_access(
    role: str,
    *,
    db_path: Path | None = None,
    evaluation_date: str | None = None,
) -> EmployeeAccessContext:
    """Resolve a role name to one verified employee and their active SQLite scopes."""
    profile = get_role_profile(role)
    eval_date = evaluation_date or settings.evaluation_date
    cutoff_utc = _normalize_eval_cutoff(eval_date)
    target_db = db_path or settings.db_path

    with _connect_readonly(target_db) as conn:
        emp_row = conn.execute(
            """
            SELECT emp_id, name, role, department, email
            FROM employees
            WHERE emp_id = ?
            """,
            (profile.employee_id,),
        ).fetchone()

        if emp_row is None:
            raise EmployeeResolutionError(
                f"Mapped employee '{profile.employee_id}' for role '{profile.role}' not found in SQLite"
            )

        if str(emp_row["role"]) != profile.role:
            raise EmployeeResolutionError(
                f"Employee '{profile.employee_id}' role mismatch in SQLite: expected '{profile.role}', got '{emp_row['role']}'"
            )

        scope_rows = conn.execute(
            """
            SELECT permission_scope
            FROM role_permissions
            WHERE emp_id = ?
              AND granted_at <= ?
              AND (revoked_at IS NULL OR revoked_at > ?)
            """,
            (profile.employee_id, cutoff_utc, cutoff_utc),
        ).fetchall()

    allowed_scopes = frozenset(str(r["permission_scope"]) for r in scope_rows)
    emp_id = str(emp_row["emp_id"])

    return EmployeeAccessContext(
        emp_id=emp_id,
        name=str(emp_row["name"]),
        role=str(emp_row["role"]),
        department=str(emp_row["department"]),
        email=str(emp_row["email"]),
        allowed_scopes=allowed_scopes,
        is_vp=emp_id in VP_EMPLOYEE_IDS,
        evaluation_date=eval_date,
    )
