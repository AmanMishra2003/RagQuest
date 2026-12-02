"""Deterministic, pre-authorized log retrieval across CSV, JSONL, and mixed .log formats."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.access import EmployeeAccessContext, can_access_log
from app.config import settings
from app.retrieval.models import RetrievedItem
from app.retrieval.query_analyzer import AnalyzedQuery

LOG_TIMESTAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(.*)$")
LOG_KV_RE = re.compile(r'(\b[a-zA-Z_][a-zA-Z0-9_]*)=("[^"]*"|\S+)')
LOG_SECRET_RE = re.compile(
    r"\b(?:password|passwd|secret_key|aws_secret|private_key|api_key|bearer)\s*[:=]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class LogFilePolicy:
    """Access-control policy for one operational log file."""

    filename: str
    file_format: str
    access_tier: str
    required_scope: str
    scope_match_mode: str = "ANY"
    vp_read_allowed: bool = True
    is_restricted: bool = False

    def to_metadata(self) -> dict[str, Any]:
        return {
            "log_file": self.filename,
            "access_tier": self.access_tier,
            "required_scope": self.required_scope,
            "scope_match_mode": self.scope_match_mode,
            "vp_read_allowed": self.vp_read_allowed,
            "is_restricted": self.is_restricted,
        }


LOG_FILE_POLICIES: dict[str, LogFilePolicy] = {
    "auth_access.log": LogFilePolicy(
        filename="auth_access.log",
        file_format="mixed_log",
        access_tier="SCOPE-GATED",
        required_scope="infra-ssh, prod-sec-admin, read-only-audit",
    ),
    "cloud_acl_audit.json": LogFilePolicy(
        filename="cloud_acl_audit.json",
        file_format="jsonl",
        access_tier="SCOPE-GATED",
        required_scope="infra-ssh, prod-sec-admin, read-only-audit",
    ),
    "moderation_audit.log": LogFilePolicy(
        filename="moderation_audit.log",
        file_format="mixed_log",
        access_tier="SCOPE-GATED",
        required_scope="mod-read, mod-write, fraud-override, dmca-review, read-only-audit",
    ),
    "rtmp_ingest.log": LogFilePolicy(
        filename="rtmp_ingest.log",
        file_format="mixed_log",
        access_tier="SCOPE-GATED",
        required_scope="repo-write, staging-deploy, prod-release, infra-ssh, read-only-audit",
    ),
    "payment_gateway.csv": LogFilePolicy(
        filename="payment_gateway.csv",
        file_format="csv",
        access_tier="SCOPE-GATED",
        required_scope="finance-ledger, payout-read, payout-approve, read-only-audit",
    ),
    "gifting_events.csv": LogFilePolicy(
        filename="gifting_events.csv",
        file_format="csv",
        access_tier="SCOPE-GATED",
        required_scope="finance-ledger, payout-read, fraud-override, analytics-read, read-only-audit",
    ),
}


def normalize_log_line(
    raw_line: str,
    *,
    file_format: str,
    csv_headers: list[str] | None = None,
) -> dict[str, Any]:
    """Normalize a CSV, JSONL, or mixed .log line while safely retaining unrecognized lines."""
    stripped = raw_line.rstrip("\r\n")
    fields: dict[str, str] = {}
    timestamp_utc = ""

    if file_format == "csv" and csv_headers:
        try:
            row = next(csv.reader(io.StringIO(stripped)))
            for col, val in zip(csv_headers, row):
                fields[col] = val
            timestamp_utc = fields.get("timestamp_utc", "")
        except csv.Error:
            pass
    elif file_format == "jsonl":
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                fields = {str(k): str(v) for k, v in parsed.items() if v is not None}
                timestamp_utc = fields.get("timestamp_utc", "")
        except json.JSONDecodeError:
            pass
    else:
        ts_match = LOG_TIMESTAMP_RE.match(stripped)
        body = stripped
        if ts_match:
            timestamp_utc = ts_match.group(1)
            body = ts_match.group(2)
        for key, val in LOG_KV_RE.findall(body):
            fields[key] = val.strip('"')

    return {
        "timestamp_utc": timestamp_utc,
        "fields": fields,
        "raw_line": stripped,
        "lower_line": stripped.lower(),
    }


class LogRetriever:
    """Deterministically searches pre-authorized raw log files preserving 1-based line numbers."""

    def __init__(self, logs_dir: Path | None = None) -> None:
        self.logs_dir = logs_dir or settings.logs_dir

    def retrieve(
        self,
        analyzed: AnalyzedQuery,
        context: EmployeeAccessContext,
        *,
        limit: int = settings.log_final_k,
        per_file_limit: int = settings.log_final_k,
    ) -> list[RetrievedItem]:
        """Scan only authorized, relevant log files and return line-cited matches."""
        if not analyzed.log_targets or limit <= 0:
            return []

        anchors = tuple(
            dict.fromkeys([*analyzed.all_entity_tokens, *analyzed.technical_tokens])
        )
        soft_terms = tuple(
            dict.fromkeys([*analyzed.name_candidates, *analyzed.keywords])
        )
        if not anchors and not soft_terms:
            return []

        # Pre-retrieval file gate: never open unauthorized log files.
        authorized_policies = [
            LOG_FILE_POLICIES[name]
            for name in analyzed.log_targets
            if name in LOG_FILE_POLICIES
            and can_access_log(LOG_FILE_POLICIES[name].to_metadata(), context)
        ]
        if not authorized_policies:
            return []

        all_items: list[RetrievedItem] = []
        for policy in authorized_policies:
            file_path = self.logs_dir / policy.filename
            if not file_path.exists():
                continue
            matches = self._scan_file(
                file_path,
                policy,
                context,
                anchors=anchors,
                soft_terms=soft_terms,
                per_file_limit=per_file_limit,
            )
            all_items.extend(matches)

        all_items.sort(key=lambda item: (item.score, -int(item.metadata.get("line_number", 0))), reverse=True)
        return all_items[:limit]

    def _scan_file(
        self,
        file_path: Path,
        policy: LogFilePolicy,
        context: EmployeeAccessContext,
        *,
        anchors: tuple[str, ...],
        soft_terms: tuple[str, ...],
        per_file_limit: int,
    ) -> list[RetrievedItem]:
        anchor_patterns = [
            re.compile(
                rf"(?<![A-Za-z0-9]){re.escape(tok.lower())}(?![0-9])"
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", tok)
                else rf"(?<![A-Za-z0-9]){re.escape(tok.lower())}(?![A-Za-z0-9])"
            )
            for tok in anchors
        ]
        soft_lowers = [
            (tok, tok.lower())
            for tok in soft_terms
            if len(tok) >= 3 and tok.lower() not in LOG_FILE_POLICIES
        ]

        scored_candidates: list[tuple[float, int, dict[str, Any]]] = []
        csv_headers: list[str] | None = None

        with file_path.open("r", encoding="utf-8", errors="replace") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                if policy.file_format == "csv" and line_number == 1:
                    csv_headers = next(csv.reader(io.StringIO(raw_line.rstrip("\r\n"))))
                    continue
                if not raw_line.strip():
                    continue

                lower_raw = raw_line.lower()
                anchor_hits = sum(1 for pat in anchor_patterns if pat.search(lower_raw))
                soft_hits = sum(1 for _, low in soft_lowers if low in lower_raw)

                if anchor_hits == 0 and (anchor_patterns or soft_hits == 0):
                    continue

                # Block any line carrying secret/credential patterns
                if LOG_SECRET_RE.search(raw_line):
                    continue

                normalized = normalize_log_line(
                    raw_line,
                    file_format=policy.file_format,
                    csv_headers=csv_headers,
                )
                line_meta = {
                    **policy.to_metadata(),
                    "line_number": line_number,
                    "timestamp_utc": normalized["timestamp_utc"],
                    "contains_secrets": False,
                }
                if not can_access_log(line_meta, context):
                    continue

                raw_score = anchor_hits * 10.0 + soft_hits * 1.5
                scored_candidates.append((raw_score, line_number, {**normalized, "meta": line_meta}))

        if not scored_candidates:
            return []

        scored_candidates.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
        max_raw = max(entry[0] for entry in scored_candidates) or 1.0
        total_matches = len(scored_candidates)

        results: list[RetrievedItem] = []
        for raw_score, line_number, entry in scored_candidates[:per_file_limit]:
            norm_score = round(min(0.98, 0.55 + 0.43 * (raw_score / max_raw)), 4)
            citation = f"[LOG: {policy.filename}:{line_number}]"
            line_meta = dict(entry["meta"])
            line_meta["total_file_matches"] = total_matches
            results.append(
                RetrievedItem(
                    item_id=f"log:{policy.filename}:{line_number}",
                    branch="logs",
                    source_type="log",
                    source_id=f"{policy.filename}:{line_number}",
                    title=f"{policy.filename} (line {line_number})",
                    citation_tag=citation,
                    content=f"{citation} {entry['raw_line']}",
                    score=norm_score,
                    metadata=line_meta,
                )
            )
        return results
