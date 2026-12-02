"""Authoritative backend role-to-employee mapping and VP-tier identities.

Frontend clients send only a job-role name. Never trust client-supplied
employee IDs or permission scopes.
"""

from __future__ import annotations

from dataclasses import dataclass

VP_EMPLOYEE_IDS: frozenset[str] = frozenset({"EMP-001", "EMP-002"})


class UnknownRoleError(ValueError):
    """Raised when a requested role is missing or not in the backend whitelist."""


@dataclass(frozen=True)
class RoleProfile:
    """Backend-owned mapping from a selectable job role to one fixed employee."""

    role: str
    employee_id: str
    name: str
    department: str

    def to_public_dict(self) -> dict[str, str]:
        """Serialize role profile for /api/roles without exposing permission scopes."""
        return {
            "role": self.role,
            "employeeId": self.employee_id,
            "name": self.name,
            "department": self.department,
        }


ROLE_PROFILES: tuple[RoleProfile, ...] = (
    RoleProfile("VP of Engineering", "EMP-002", "Meera Krishnan", "Engineering"),
    RoleProfile("VP of Partnerships", "EMP-001", "Siddharth Kapoor", "Partnerships"),
    RoleProfile("Backend Engineer", "EMP-052", "Aarav Shetty", "Engineering"),
    RoleProfile("Frontend Engineer", "EMP-023", "Harish Pandey", "Engineering"),
    RoleProfile("Platform Engineer", "EMP-012", "Divya Sinha", "Engineering"),
    RoleProfile("QA Engineer", "EMP-033", "Esha Purohit", "Engineering"),
    RoleProfile("Release Manager", "EMP-022", "Vikram Mehta", "Engineering"),
    RoleProfile("Build & Release Engineer", "EMP-034", "Aditi Vaidya", "Infrastructure"),
    RoleProfile("Cloud Network Engineer", "EMP-004", "Akash Saxena", "Infrastructure"),
    RoleProfile("DevOps Engineer", "EMP-087", "Ananya Rao", "Infrastructure"),
    RoleProfile("Junior SRE", "EMP-104", "Rohan Verma", "Infrastructure"),
    RoleProfile("On-Call SRE Lead", "EMP-015", "Kabir Deshmukh", "Infrastructure"),
    RoleProfile("Site Reliability Engineer", "EMP-013", "Ishaan Khanna", "Infrastructure"),
    RoleProfile("Systems Engineer", "EMP-024", "Esha Singh", "Infrastructure"),
    RoleProfile("Creator Onboarding Specialist", "EMP-005", "Divya Tiwari", "Partnerships"),
    RoleProfile("Partner Success Manager", "EMP-035", "Divya Chopra", "Partnerships"),
    RoleProfile("Senior Account Manager", "EMP-031", "Arjun Sen", "Partnerships"),
    RoleProfile("Content Moderator", "EMP-006", "Tarun Doshi", "Trust & Safety"),
    RoleProfile("Moderation Lead", "EMP-054", "Devika Nair", "Trust & Safety"),
    RoleProfile("Policy Enforcement Specialist", "EMP-026", "Sameer Hegde", "Trust & Safety"),
    RoleProfile("Trust & Safety Analyst", "EMP-016", "Maya Mukherjee", "Trust & Safety"),
    RoleProfile("Accounts Payable Specialist", "EMP-007", "Sahil Pillai", "Finance"),
    RoleProfile("Finance Operations Lead", "EMP-040", "Priya Sharma", "Finance"),
    RoleProfile("Payroll & Payouts Associate", "EMP-017", "Karthik Shukla", "Finance"),
    RoleProfile("Compliance Analyst", "EMP-020", "Nandini Purohit", "Legal"),
    RoleProfile("DMCA Operations Specialist", "EMP-010", "Vivek Bhat", "Legal"),
    RoleProfile("Legal Counsel", "EMP-050", "Amrita Mahajan", "Legal"),
    RoleProfile("Creator Communications Associate", "EMP-018", "Aditi Mahajan", "Communications"),
    RoleProfile("PR & Comms Manager", "EMP-125", "Sneha Kulkarni", "Communications"),
    RoleProfile("Social Media Specialist", "EMP-028", "Ashwin Sethi", "Communications"),
    RoleProfile("Product Manager", "EMP-039", "Shubham Joshi", "Product"),
    RoleProfile("UX Designer", "EMP-009", "Tarun Kulkarni", "Product"),
    RoleProfile("People Operations Partner", "EMP-011", "Sahil Kohli", "HR"),
    RoleProfile("Technical Recruiter", "EMP-042", "Tarun Venkatesh", "HR"),
)

ROLE_TO_PROFILE: dict[str, RoleProfile] = {p.role: p for p in ROLE_PROFILES}


def get_role_profile(role: str) -> RoleProfile:
    """Resolve a selectable role name to its fixed backend RoleProfile."""
    normalized = role.strip() if isinstance(role, str) else ""
    profile = ROLE_TO_PROFILE.get(normalized)
    if profile is None:
        raise UnknownRoleError(f"Unknown or unsupported role: {role!r}")
    return profile


def list_public_roles() -> list[dict[str, str]]:
    """Return all selectable role profiles for the frontend dropdown."""
    return [profile.to_public_dict() for profile in ROLE_PROFILES]
