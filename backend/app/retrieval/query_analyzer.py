"""Deterministic query analyzer extracting MWI entities, technical anchors, intents, and keywords."""

from __future__ import annotations

import re
from dataclasses import dataclass

ENTITY_PATTERNS: dict[str, re.Pattern[str]] = {
    "emp_ids": re.compile(r"\b(EMP-\d+)\b", re.IGNORECASE),
    "creator_ids": re.compile(r"\b(CR-\d+)\b", re.IGNORECASE),
    "agency_ids": re.compile(r"\b(AG-\d+)\b", re.IGNORECASE),
    "payout_ids": re.compile(r"\b(PAY-\d+)\b", re.IGNORECASE),
    "txn_ids": re.compile(r"\b(TXN-\d+)\b", re.IGNORECASE),
    "gateway_refs": re.compile(r"\b(PGW-\d+)\b", re.IGNORECASE),
    "viewer_ids": re.compile(r"\b(VWR-\d+)\b", re.IGNORECASE),
    "incident_ids": re.compile(r"\b(INC-\d{4}-\d+)\b", re.IGNORECASE),
    "project_ids": re.compile(r"\b(PRJ-\d+)\b", re.IGNORECASE),
    "strike_ids": re.compile(r"\b(STR-\d+)\b", re.IGNORECASE),
    "override_ids": re.compile(r"\b(OVR-\d+)\b", re.IGNORECASE),
    "email_ids": re.compile(r"\b(EM-\d+)\b", re.IGNORECASE),
    "slack_ids": re.compile(r"\b(SL-\d+)\b", re.IGNORECASE),
    "stream_key_ids": re.compile(r"\b(SK-\d+)\b", re.IGNORECASE),
}

TECHNICAL_PATTERNS: tuple[tuple[re.Pattern[str], bool], ...] = (
    (re.compile(r"\b(PG_ERR_\d+)\b", re.IGNORECASE), True),
    (re.compile(r"(s3://[^\s,;'\")?!]+)", re.IGNORECASE), False),
    (re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b"), False),
    (re.compile(r"\b(ingest-bom-\d+)\b", re.IGNORECASE), False),
    (re.compile(r"\b(2026-\d{2}-\d{2})\b"), False),
    (
        re.compile(
            r"\b(SEV-[12]|DENIED|FAILED|FROZEN|PENDING|PAID|ACTIVE|SUPER_CROWN|STAR_BADGE|"
            r"MWI_GEMS|SQL_EXEC|PUT_BUCKET_ACL|GET_OBJECT|LIST_BUCKET|KMS_DECRYPT|"
            r"STREAM_START|STREAM_END|FRAME_DROP_WARN|ERR_DROP_CONN|STREAM_KEY_ROTATED|"
            r"PAYMENT_CAPTURED|AUTH_INIT|VPN_SSO|GIT_SSH|OOM)\b",
            re.IGNORECASE,
        ),
        True,
    ),
)

PHRASE_SYNONYMS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("public acl", ("PUT_BUCKET_ACL", "public-read")),
    ("public-read", ("PUT_BUCKET_ACL", "public-read")),
    ("chargeback", ("PG_ERR_4092", "FAILED")),
    ("reversal", ("PG_ERR_4092", "FAILED")),
    ("super crown", ("SUPER_CROWN",)),
    ("super-crown", ("SUPER_CROWN",)),
    ("star badge", ("STAR_BADGE",)),
    ("delete moderation", ("SQL_EXEC", "DELETE")),
    ("moderation history", ("SQL_EXEC", "DELETE", "pg-audit-guard")),
    ("ssh", ("GIT_SSH", "sshd", "bastion")),
    ("vpn", ("VPN_SSO", "vpn-gw")),
    ("saml", ("VPN_SSO", "SAML")),
    ("gifting ring", ("SUPER_CROWN", "gifting")),
    ("out of memory", ("OOM", "ERR_DROP_CONN")),
)

QUERY_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "all",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "between",
        "by",
        "can",
        "check",
        "company",
        "could",
        "details",
        "did",
        "do",
        "does",
        "explain",
        "file",
        "files",
        "find",
        "for",
        "from",
        "get",
        "give",
        "happened",
        "has",
        "have",
        "how",
        "in",
        "info",
        "information",
        "into",
        "is",
        "it",
        "list",
        "log",
        "logs",
        "me",
        "mwi",
        "of",
        "on",
        "or",
        "please",
        "record",
        "records",
        "show",
        "summarize",
        "summary",
        "tell",
        "that",
        "the",
        "their",
        "them",
        "there",
        "these",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
    }
)

NON_NAME_STARTERS: frozenset[str] = frozenset(
    {
        "What",
        "Who",
        "Where",
        "When",
        "Why",
        "How",
        "Show",
        "List",
        "Tell",
        "Give",
        "Check",
        "Find",
        "Explain",
        "Summarize",
        "Please",
        "Can",
        "Could",
        "Are",
        "Is",
        "Did",
        "Do",
        "Does",
        "Which",
        "Get",
        "Compare",
    }
)

AGGREGATION_HINT_RE = re.compile(
    r"\b(?:how many|count|total|sum|average|avg|top\s+\d*|highest|lowest|breakdown)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AnalyzedQuery:
    """Structured representation of a user question for all three retrieval branches."""

    raw_question: str
    entity_ids: dict[str, tuple[str, ...]]
    technical_tokens: tuple[str, ...]
    name_candidates: tuple[str, ...]
    sql_intents: tuple[str, ...]
    log_targets: tuple[str, ...]
    wants_aggregation: bool
    keywords: tuple[str, ...]

    @property
    def all_entity_tokens(self) -> tuple[str, ...]:
        tokens: list[str] = []
        for values in self.entity_ids.values():
            tokens.extend(values)
        return tuple(dict.fromkeys(tokens))


def _dedupe(seq: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(item for item in seq if item))


class QueryAnalyzer:
    """Extracts deterministic entity IDs, anchors, intents, log targets, and keywords."""

    def analyze(self, question: str) -> AnalyzedQuery:
        cleaned = " ".join(question.strip().split())
        lowered = cleaned.lower()

        entity_ids: dict[str, tuple[str, ...]] = {}
        matched_spans: set[str] = set()
        for key, pattern in ENTITY_PATTERNS.items():
            found = [match.upper() for match in pattern.findall(cleaned)]
            entity_ids[key] = _dedupe(found)
            matched_spans.update(item.lower() for item in found)

        tech_tokens: list[str] = []
        for pattern, should_upper in TECHNICAL_PATTERNS:
            for match in pattern.findall(cleaned):
                token = match.upper() if should_upper else match
                tech_tokens.append(token)
                matched_spans.add(token.lower())

        synonym_tokens: list[str] = []
        for phrase, expansions in PHRASE_SYNONYMS:
            if re.search(rf"\b{re.escape(phrase)}\b", lowered):
                synonym_tokens.extend(expansions)

        # Extract CamelCase/alphanumeric handles (e.g. VortexPlays, NovaTalent, PhantomHub30)
        # and multi-word proper names (e.g. Siddharth Kapoor, Apex Creators Guild).
        names: list[str] = []
        for handle in re.findall(r"\b[A-Z][a-z]+[A-Z0-9][a-zA-Z0-9]*\b", cleaned):
            if handle not in NON_NAME_STARTERS and handle.lower() not in matched_spans:
                names.append(handle)
        for phrase in re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2}\b", cleaned):
            words = phrase.split()
            if words[0] in NON_NAME_STARTERS:
                phrase = " ".join(words[1:])
            if phrase and " " in phrase and phrase.lower() not in matched_spans:
                names.append(phrase)
        # Single capitalized agency/brand words mid-sentence (excluding common nouns/starters)
        for word in re.findall(r"(?<!^)\b([A-Z][a-z]{3,})\b", cleaned):
            if (
                word not in NON_NAME_STARTERS
                and word.lower() not in QUERY_STOPWORDS
                and word.lower() not in matched_spans
                and word not in {"Creator", "Partner", "Affiliate", "Standard", "Finance", "Legal", "Slack"}
            ):
                names.append(word)

        wants_agg = bool(AGGREGATION_HINT_RE.search(cleaned))

        # Filtered content keywords
        raw_tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_.:/-]{1,}", lowered)
        keywords: list[str] = []
        for tok in raw_tokens:
            clean_tok = tok.strip(".,:;!?()[]{}\"'")
            if len(clean_tok) < 3:
                continue
            if clean_tok in QUERY_STOPWORDS:
                continue
            if clean_tok in matched_spans:
                continue
            keywords.append(clean_tok)
        for syn in synonym_tokens:
            keywords.append(syn.lower())

        sql_intents = self._infer_sql_intents(lowered, entity_ids, tech_tokens, names)
        log_targets = self._infer_log_targets(lowered, entity_ids, tech_tokens)

        return AnalyzedQuery(
            raw_question=cleaned,
            entity_ids=entity_ids,
            technical_tokens=_dedupe(tech_tokens + synonym_tokens),
            name_candidates=_dedupe(names),
            sql_intents=sql_intents,
            log_targets=log_targets,
            wants_aggregation=wants_agg,
            keywords=_dedupe(keywords),
        )

    @staticmethod
    def _infer_sql_intents(
        lowered: str,
        entity_ids: dict[str, tuple[str, ...]],
        tech_tokens: list[str],
        names: list[str],
    ) -> tuple[str, ...]:
        tables: list[str] = []
        has_cr = bool(entity_ids["creator_ids"])
        has_emp = bool(entity_ids["emp_ids"])
        has_ag = bool(entity_ids["agency_ids"])

        if has_emp or any(w in lowered for w in ("employee", "staff", "manager", "department", "workstation", "who is", "lead")):
            tables.append("employees")
        if entity_ids["project_ids"] or any(w in lowered for w in ("project", "roadmap", "milestone", "target date")):
            tables.append("projects")
        if entity_ids["incident_ids"] or any(w in lowered for w in ("incident", "sev-1", "sev-2", "outage", "breach")):
            tables.append("incidents")
        if has_cr or has_ag or names or any(w in lowered for w in ("creator", "kyc", "watch hour", "ad split", "ad-revenue", "tier")):
            tables.append("creators")
        if has_ag or names or any(w in lowered for w in ("agency", "agencies", "commission", "novatalent", "apex creators")):
            tables.append("agencies")
        if has_cr or any(w in lowered for w in ("throttle", "discovery", "is_live", "channel status", "strike count")):
            tables.append("channel_status")
        if entity_ids["strike_ids"] or has_cr or any(w in lowered for w in ("dmca", "strike", "copyright", "takedown", "claimant")):
            tables.append("dmca_strikes")
        if entity_ids["override_ids"] or has_cr or any(w in lowered for w in ("fraud", "override", "gifting ring")):
            tables.append("fraud_overrides")
        if entity_ids["payout_ids"] or has_cr or any(w in lowered for w in ("payout", "settlement", "gross", "net", "frozen", "approved")):
            tables.append("payouts")
        if entity_ids["txn_ids"] or entity_ids["viewer_ids"] or has_cr or any(
            w in lowered for w in ("transaction", "revenue", "subscription", "gems", "super crown", "super-crown", "amount")
        ):
            tables.append("transactions")
        if any(w in lowered for w in ("permission", "scope", "revoked", "role_permissions")):
            tables.append("role_permissions")

        # Fallback: if a technical error or name appeared without explicit table keyword
        if not tables and any(t.startswith("PG_ERR_") for t in tech_tokens):
            tables.extend(["transactions", "payouts"])

        return _dedupe(tables)

    @staticmethod
    def _infer_log_targets(
        lowered: str,
        entity_ids: dict[str, tuple[str, ...]],
        tech_tokens: list[str],
    ) -> tuple[str, ...]:
        targets: list[str] = []
        has_cr = bool(entity_ids["creator_ids"])
        has_emp = bool(entity_ids["emp_ids"])
        has_ip = any("." in tok and tok[0].isdigit() for tok in tech_tokens)
        has_s3 = any(tok.lower().startswith("s3://") for tok in tech_tokens)

        if has_emp or has_ip or any(
            w in lowered for w in ("auth", "ssh", "vpn", "sso", "saml", "login", "bastion", "workstation", "mfa", "session")
        ):
            targets.append("auth_access.log")

        if has_s3 or has_ip or has_emp or any(
            w in lowered for w in ("acl", "bucket", "s3", "kms", "public-read", "public acl", "exfiltrat", "scrape")
        ):
            targets.append("cloud_acl_audit.json")

        if entity_ids["viewer_ids"] or has_cr or any(
            w in lowered for w in ("gift", "gifting", "super crown", "super-crown", "star badge", "velocity", "ring")
        ):
            targets.append("gifting_events.csv")

        if has_cr or has_emp or any(
            w in lowered for w in ("moderation", "sql_exec", "delete", "pg-audit-guard", "mute", "mature", "quarantine", "spam")
        ):
            targets.append("moderation_audit.log")

        if entity_ids["txn_ids"] or entity_ids["gateway_refs"] or any(t.startswith("PG_ERR_") for t in tech_tokens) or any(
            w in lowered for w in ("payment", "gateway", "chargeback", "reversal", "upi", "pg_err", "captured")
        ):
            targets.append("payment_gateway.csv")

        if has_cr or entity_ids["stream_key_ids"] or entity_ids["incident_ids"] or any(
            w in lowered for w in ("rtmp", "ingest", "hls", "transcoder", "bitrate", "codec", "oom", "drop", "stream")
        ):
            targets.append("rtmp_ingest.log")

        return _dedupe(targets)
