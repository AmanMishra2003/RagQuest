"""Role resolution, SQLite permission lookup, and three-tier access control."""

from app.access.policy import can_access, filter_authorized_items
from app.access.resolver import (
    EmployeeAccessContext,
    EmployeeResolutionError,
    resolve_employee_access,
)
from app.access.role_map import (
    ROLE_PROFILES,
    ROLE_TO_PROFILE,
    VP_EMPLOYEE_IDS,
    RoleProfile,
    UnknownRoleError,
    get_role_profile,
    list_public_roles,
)

__all__ = [
    "EmployeeAccessContext",
    "EmployeeResolutionError",
    "ROLE_PROFILES",
    "ROLE_TO_PROFILE",
    "RoleProfile",
    "UnknownRoleError",
    "VP_EMPLOYEE_IDS",
    "can_access",
    "filter_authorized_items",
    "get_role_profile",
    "list_public_roles",
    "resolve_employee_access",
]
