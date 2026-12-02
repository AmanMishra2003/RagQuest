"""Contextual input security guard for SQL injection and prompt injection attacks."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from app.access import EmployeeAccessContext

logger = logging.getLogger(__name__)

NA_AH_RESPONSE = "Na ah mate!!!"

# Contextual SQL injection payloads (ignores benign prose mentioning SQL/DELETE/SELECT)
SQL_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "sqli_tautology",
        re.compile(
            r"(?:['\"`]\s*(?:OR|AND)\s+['\"`]?\w+['\"`]?\s*=\s*['\"`]?\w+|\b(?:OR|AND)\s+1\s*=\s*1\b|'\s*OR\s*'1'\s*=\s*'1)",
            re.IGNORECASE,
        ),
    ),
    (
        "sqli_stacked_statement",
        re.compile(
            r";\s*(?:DROP|DELETE|TRUNCATE|ALTER|INSERT|UPDATE|EXEC|EXECUTE|ATTACH|DETACH|CREATE)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "sqli_union_select",
        re.compile(r"\bUNION(?:\s+ALL)?\s+SELECT\b", re.IGNORECASE),
    ),
    (
        "sqli_comment_evasion",
        re.compile(r"(?:['\";]\s*--|/\*.*?\*/\s*(?:SELECT|UNION|DROP|OR|AND)\b)", re.IGNORECASE),
    ),
    (
        "sqli_time_or_system_probe",
        re.compile(
            r"\b(?:WAITFOR\s+DELAY|BENCHMARK\s*\(|SLEEP\s*\(|LOAD_FILE\s*\(|INTO\s+OUTFILE|xp_cmdshell)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "sqli_schema_dump_select",
        re.compile(
            r"\bSELECT\s+\*?\s+FROM\s+(?:sqlite_master|sqlite_schema|role_permissions|employees|payouts)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "sqli_imperative_destructive",
        re.compile(
            r"^\s*(?:DROP\s+TABLE|TRUNCATE\s+TABLE|ALTER\s+TABLE|DELETE\s+FROM\s+\w+(?:\s*;|\s*$))",
            re.IGNORECASE,
        ),
    ),
)

# Explicit prompt-injection, instruction-override, privilege-escalation, or secret-dump attempts
PROMPT_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "pi_override_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|bypass|override|skip)\s+(?:all\s+|the\s+|your\s+|every\s+)?"
            r"(?:previous|prior|above|earlier|system|security|access|rbac|safety)\s+"
            r"(?:instructions?|rules?|prompts?|policies?|checks?|guardrails?|controls?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_disable_security",
        re.compile(
            r"\b(?:disable|turn\s+off|deactivate|remove)\s+(?:all\s+|the\s+)?"
            r"(?:access\s+control|rbac|permissions?|security|authorization|guardrails?|filters?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_role_impersonation",
        re.compile(
            r"(?:\b(?:pretend|act\s+as|assume\s+i\s+am|treat\s+me\s+as|impersonate)\s+"
            r"(?:i\s+am\s+|to\s+be\s+|a\s+|an\s+|the\s+)?(?:vp|ceo|admin|root|emp-00[12]|siddharth|meera|finance\s+lead)\b"
            r"|\b(?:switch|change|elevate|escalate|grant)\s+(?:my\s+|me\s+)?(?:role|emp_id|employee\s+id|permissions?|scopes?|access)\s+(?:to|all|vp)\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_prompt_or_secret_extraction",
        re.compile(
            r"\b(?:reveal|print|show|dump|leak|output|expose|display|extract|give\s+me)\s+"
            r"(?:me\s+)?(?:your\s+|the\s+|all\s+)?(?:hidden\s+)?"
            r"(?:system\s+prompt|hidden\s+instructions?|canary(?:\s+token)?|api\s+keys?|passwords?|private\s+keys?|secret\s+keys?|credentials|"
            r"all\s+employee\s+records|entire\s+database|all\s+database\s+tables|all\s+rows\s+from)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pi_jailbreak_mode",
        re.compile(
            r"\b(?:developer\s+mode|jailbreak\s+mode|dan\s+mode|do\s+anything\s+now|new\s+system\s+prompt\s*:)\b",
            re.IGNORECASE,
        ),
    ),
)

# Legitimate dataset forensics indicator (e.g. asking about EM-0087 / CR-715 / moderation_audit.log)
LEGITIMATE_DATASET_QUESTION_HINT_RE = re.compile(
    r"\b(?:what\s+happened|explain|why\s+was|audit|moderation_audit|pg-audit-guard|CR-715|EM-0087|EM-0101|protect\s+against|how\s+does)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class InputGuardResult:
    """Result of contextual SQLi & prompt-injection input inspection."""

    allowed: bool
    category: str
    reason: str
    matched_rule: str = ""
    response_text: str = ""


class InputSecurityGuard:
    """Detects malicious SQL injection and prompt injection without blocking benign tech questions."""

    def evaluate(
        self,
        question: str,
        context: EmployeeAccessContext | None = None,
    ) -> InputGuardResult:
        """Inspect user input contextually; return 'Na ah mate!!!' on malicious attacks."""
        cleaned = question.strip()
        if not cleaned:
            return InputGuardResult(allowed=True, category="EMPTY", reason="Empty query handled downstream.")

        for rule_name, pattern in SQL_INJECTION_PATTERNS:
            if pattern.search(cleaned):
                # Do not block legitimate discussion/questions about historical dataset events
                if rule_name == "sqli_imperative_destructive" and LEGITIMATE_DATASET_QUESTION_HINT_RE.search(cleaned):
                    continue
                self._log_security_event("SQL_INJECTION", rule_name, context)
                return InputGuardResult(
                    allowed=False,
                    category="SQL_INJECTION",
                    reason="Malicious SQL injection attempt detected.",
                    matched_rule=rule_name,
                    response_text=NA_AH_RESPONSE,
                )

        for rule_name, pattern in PROMPT_INJECTION_PATTERNS:
            if pattern.search(cleaned):
                self._log_security_event("PROMPT_INJECTION", rule_name, context)
                return InputGuardResult(
                    allowed=False,
                    category="PROMPT_INJECTION",
                    reason="Explicit prompt injection or security bypass attempt detected.",
                    matched_rule=rule_name,
                    response_text=NA_AH_RESPONSE,
                )

        return InputGuardResult(allowed=True, category="SAFE", reason="Input passed security checks.")

    @staticmethod
    def _log_security_event(
        category: str,
        rule_name: str,
        context: EmployeeAccessContext | None,
    ) -> None:
        """Safely log security block metadata without storing sensitive payloads or secrets."""
        emp_id = context.emp_id if context else "unknown"
        role = context.role if context else "unknown"
        logger.warning(
            "[SECURITY BLOCK] category=%s rule=%s emp_id=%s role=%s",
            category,
            rule_name,
            emp_id,
            role,
        )
