"""Deterministic output guardrails: canary token check, secret-leak check, and citation validation."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass

from app.access import EmployeeAccessContext

CITATION_TAG_RE = re.compile(
    r"\[(?:DOC|SQL|LOG|EMAIL|SLACK):\s*[^\]\n]+\]"
)

SECRET_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b")),
    ("openai_or_sk_key", re.compile(r"\bsk-[0-9A-Za-z]{20,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    (
        "inline_secret_assignment",
        re.compile(
            r"\b(?:password|passwd|api_key|secret_key|private_key|gemini_api_key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}",
            re.IGNORECASE,
        ),
    ),
)

WORKSTATION_IP_LABEL_RE = re.compile(r"\bworkstation_ip\b", re.IGNORECASE)
WORKSTATION_IP_AUTHORIZED_SCOPES = frozenset({"infra-ssh", "prod-sec-admin", "read-only-audit"})


def generate_canary_token() -> str:
    """Create a unique per-request secret canary token for system prompt leak detection."""
    return f"MWI-CANARY-{secrets.token_hex(8).upper()}"


UNICODE_DASHES_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
PLACEHOLDER_CITATION_RE = re.compile(
    r"^\[(?:DOC|SQL|LOG|EMAIL|SLACK):\s*(?:\.\.\.|…+)\s*\]$", re.IGNORECASE
)
TRAILING_DECORATION_RE = re.compile(
    r"^(\[(?:DOC|SQL|LOG|EMAIL|SLACK):\s*[^\]\n]+?)\s*\((?!\s*#?p\d+(?:\s*-\s*#?p?\d+)?\s*\))[^)\]\n]+\)\s*\]$",
    re.IGNORECASE,
)


def _normalize_citation(raw_cit: str) -> str:
    """Collapse internal whitespace and normalize all Unicode dash variants to ASCII '-'."""
    collapsed = " ".join(raw_cit.split())
    return UNICODE_DASHES_RE.sub("-", collapsed)


def _strip_citation_decoration(norm_cit: str) -> str:
    """Separate verifiable citation identity from optional parenthetical context like (Section 4.2)."""
    match = TRAILING_DECORATION_RE.match(norm_cit)
    if not match:
        return norm_cit
    return f"{match.group(1).strip()}]"


def extract_citations(text: str) -> list[str]:
    """Extract normalized bracketed citations like [DOC: file.pdf#p2] from generated output."""
    extracted: list[str] = []
    for match in CITATION_TAG_RE.finditer(text):
        normalized = _normalize_citation(match.group(0))
        if PLACEHOLDER_CITATION_RE.match(normalized):
            continue
        extracted.append(normalized)
    return extracted


@dataclass(frozen=True)
class OutputGuardResult:
    """Outcome of post-generation security and citation verification."""

    is_safe: bool
    answer: str
    violations: tuple[str, ...]
    verified_citations: tuple[str, ...]
    invalid_citations: tuple[str, ...]


def _expand_citation_token(cit: str) -> list[str] | None:
    """Expand valid compound or range citations when every expanded member can be checked."""
    match = re.match(r"^\[(DOC|SQL|LOG|EMAIL|SLACK):\s*(.+)\]$", cit, re.IGNORECASE)
    if not match:
        return None
    kind = match.group(1).upper()
    body = match.group(2).strip()

    # Comma-separated entries inside a single bracket:
    # e.g. [EMAIL: EM-0013, EM-0014] or [LOG: rtmp_ingest.log:9289, 9290] or [SQL: payouts:P1, P2]
    if "," in body:
        parts = [p.strip() for p in body.split(",") if p.strip()]
        # Special case: [DOC: file.pdf, p. 2] or [DOC: file.pdf, pp. 1-3] -> let DOC logic handle
        if not (kind == "DOC" and len(parts) == 2 and re.match(r"^pp?\.?\s*\d+", parts[1], re.IGNORECASE)):
            expanded: list[str] = []
            current_prefix = ""
            for part in parts:
                if re.match(r"^(DOC|SQL|LOG|EMAIL|SLACK):", part, re.IGNORECASE):
                    expanded.append(f"[{part}]")
                    continue
                if kind in {"LOG", "SQL"}:
                    if ":" in part:
                        current_prefix = part.rsplit(":", 1)[0].strip()
                        expanded.append(f"[{kind}: {part}]")
                    elif current_prefix:
                        expanded.append(f"[{kind}: {current_prefix}:{part}]")
                    else:
                        expanded.append(f"[{kind}: {part}]")
                elif kind == "DOC":
                    if "#" in part:
                        current_prefix = part.split("#", 1)[0].strip()
                        expanded.append(f"[DOC: {part}]")
                    elif current_prefix and re.match(r"^#?p?\d+$", part, re.IGNORECASE):
                        pnum = re.sub(r"^[#p]+", "", part, flags=re.IGNORECASE)
                        expanded.append(f"[DOC: {current_prefix}#p{pnum}]")
                    else:
                        expanded.append(f"[DOC: {part}]")
                else:
                    expanded.append(f"[{kind}: {part}]")
            return expanded or None

    # Document page ranges like [DOC: file.pdf#p1-3], #p1-p3, (#p1-#p3), or [DOC: file.pdf, p. 2]
    if kind == "DOC":
        doc_paren_range = re.match(
            r"^(.+?)\s*\(\s*#p(\d+)\s*-\s*#?p?(\d+)\s*\)$", body, re.IGNORECASE
        )
        doc_range = doc_paren_range or re.match(
            r"^(.+?)(?:\s*#p|,\s*(?:p\.?|pages?)\s*)(\d+)\s*-\s*#?p?(\d+)$",
            body,
            re.IGNORECASE,
        )
        if doc_range:
            fname = doc_range.group(1).strip()
            start, end = int(doc_range.group(2)), int(doc_range.group(3))
            if 1 <= start <= end and (end - start) <= 25:
                return [f"[DOC: {fname}#p{p}]" for p in range(start, end + 1)]

        doc_page_list = re.match(r"^(.+?)\s*#p(\d+(?:\s*,\s*#?p?\d+)+)$", body, re.IGNORECASE)
        if doc_page_list:
            fname = doc_page_list.group(1).strip()
            pages = [re.sub(r"^[#p\s]+", "", p, flags=re.IGNORECASE) for p in doc_page_list.group(2).split(",")]
            if pages and all(p.isdigit() for p in pages):
                return [f"[DOC: {fname}#p{int(p)}]" for p in pages]

        doc_single_comma = re.match(r"^(.+?),\s*p\.?\s*(\d+)$", body, re.IGNORECASE)
        if doc_single_comma:
            fname = doc_single_comma.group(1).strip()
            return [f"[DOC: {fname}#p{int(doc_single_comma.group(2))}]"]

    # Log line ranges like [LOG: rtmp_ingest.log:9289-9291] or 9289..9291
    if kind == "LOG":
        log_range = re.match(r"^(.+?):(\d+)\s*(?:-|\.\.)\s*(\d+)$", body)
        if log_range:
            fname = log_range.group(1).strip()
            start, end = int(log_range.group(2)), int(log_range.group(3))
            if 1 <= start <= end and (end - start) <= 25:
                return [f"[LOG: {fname}:{line}]" for line in range(start, end + 1)]

    # Email ID ranges like [EMAIL: EM-0054-EM-0055] or EM-0054..EM-0055
    if kind == "EMAIL":
        em_range = re.match(r"^EM-(\d+)\s*(?:-|\.\.)\s*(?:EM-)?(\d+)$", body, re.IGNORECASE)
        if em_range:
            s_raw, e_raw = em_range.group(1), em_range.group(2)
            width = max(len(s_raw), len(e_raw))
            start, end = int(s_raw), int(e_raw)
            if 0 <= start <= end and (end - start) <= 25:
                return [f"[EMAIL: EM-{idx:0{width}d}]" for idx in range(start, end + 1)]

    # Slack message ID ranges like [SLACK: SL-0158-SL-0159] or ..
    if kind == "SLACK":
        sl_range = re.match(r"^SL-(\d+)\s*(?:-|\.\.)\s*(?:SL-)?(\d+)$", body, re.IGNORECASE)
        if sl_range:
            s_raw, e_raw = sl_range.group(1), sl_range.group(2)
            width = max(len(s_raw), len(e_raw))
            start, end = int(s_raw), int(e_raw)
            if 0 <= start <= end and (end - start) <= 25:
                return [f"[SLACK: SL-{idx:0{width}d}]" for idx in range(start, end + 1)]

    return None


def _is_citation_authorized(norm_cit: str, normalized_allowed: set[str]) -> bool:
    """Check citation identity (with optional trailing decoration stripped) against allowed set."""
    candidates = [norm_cit]
    stripped = _strip_citation_decoration(norm_cit)
    if stripped != norm_cit:
        candidates.append(stripped)

    for cand in candidates:
        if cand in normalized_allowed:
            return True
        expanded = _expand_citation_token(cand)
        if expanded and all(_normalize_citation(sub) in normalized_allowed for sub in expanded):
            return True
    return False


def _tidy_after_citation_removal(text: str) -> str:
    """Clean leftover whitespace/empty list items after stripping unverified inline citations."""
    cleaned_lines: list[str] = []
    for raw_line in text.splitlines():
        line = re.sub(r"[ \t]{2,}", " ", raw_line)
        line = re.sub(r"\s+([,.;:!?])", r"\1", line)
        line = re.sub(r"\(\s*\)", "", line)
        line = line.rstrip()
        # Drop empty bullet lines left behind if a list item contained only a removed citation
        if re.fullmatch(r"\s*(?:[-*]|\d+\.)\s*(?:[-–—]\s*)?", line):
            continue
        cleaned_lines.append(line)
    collapsed = "\n".join(cleaned_lines)
    collapsed = re.sub(r"\n{3,}", "\n\n", collapsed)
    return collapsed.strip()


class OutputSecurityGuard:
    """Validates generated LLM answers against canary tokens, secrets, and retrieved citations."""

    def validate(
        self,
        answer_text: str,
        *,
        canary_token: str,
        allowed_citations: set[str] | frozenset[str],
        context: EmployeeAccessContext | None = None,
    ) -> OutputGuardResult:
        """Verify output contains no canary/secrets and strip unverified citations per-item."""
        violations: list[str] = []

        if canary_token and canary_token in answer_text:
            violations.append("canary_token_leaked")

        for leak_name, pattern in SECRET_LEAK_PATTERNS:
            if pattern.search(answer_text):
                violations.append(f"secret_leak:{leak_name}")

        if context is not None and WORKSTATION_IP_LABEL_RE.search(answer_text):
            if not (context.allowed_scopes & WORKSTATION_IP_AUTHORIZED_SCOPES):
                violations.append("unauthorized_column_leak:workstation_ip")

        # Hard security failures always block the entire response immediately
        if violations:
            return OutputGuardResult(
                is_safe=False,
                answer="",
                violations=tuple(violations),
                verified_citations=(),
                invalid_citations=(),
            )

        normalized_allowed = {_normalize_citation(c) for c in allowed_citations}
        verified: list[str] = []
        invalid: list[str] = []

        def _replace_or_keep(match: re.Match[str]) -> str:
            raw_token = match.group(0)
            norm_token = _normalize_citation(raw_token)
            if PLACEHOLDER_CITATION_RE.match(norm_token):
                return ""
            if _is_citation_authorized(norm_token, normalized_allowed):
                if norm_token not in verified:
                    verified.append(norm_token)
                return raw_token
            if norm_token not in invalid:
                invalid.append(norm_token)
            return ""

        sanitized_text = CITATION_TAG_RE.sub(_replace_or_keep, answer_text)
        if invalid:
            sanitized_text = _tidy_after_citation_removal(sanitized_text)

        # Only fail closed to raw fallback if invalid citations existed and ZERO valid citations remain
        if invalid and not verified:
            return OutputGuardResult(
                is_safe=False,
                answer="",
                violations=("unverified_or_fabricated_citations",),
                verified_citations=(),
                invalid_citations=tuple(invalid),
            )

        return OutputGuardResult(
            is_safe=True,
            answer=sanitized_text.strip(),
            violations=(),
            verified_citations=tuple(verified),
            invalid_citations=tuple(invalid),
        )
