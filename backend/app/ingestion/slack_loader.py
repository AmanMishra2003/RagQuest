"""Slack channel, user, and thread-window loader and chunking functions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from app.config import settings
from app.ingestion.policy_registry import get_slack_channel_policy, policy_to_metadata_kwargs
from app.ingestion.schema import build_chunk_metadata, split_text_with_prefix


def _resolve_channel_member_emp_ids(
    channel_meta: dict[str, Any],
    users_by_id: dict[str, dict[str, Any]],
) -> str:
    """Resolve channel member_user_ids into sorted comma-separated emp_ids."""
    emp_ids: set[str] = set()
    for user_id in channel_meta.get("member_user_ids") or []:
        user = users_by_id.get(str(user_id))
        if user and user.get("emp_id"):
            emp_ids.add(str(user["emp_id"]).strip())
    return ",".join(sorted(emp_ids))


def group_slack_threads(messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group Slack messages by (channel_id, thread_ts) in chronological order."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for msg in messages:
        key = (str(msg["channel_id"]), str(msg["thread_ts"]))
        grouped.setdefault(key, []).append(msg)

    threads: list[list[dict[str, Any]]] = []
    for key in sorted(grouped.keys(), key=lambda item: (item[1], item[0])):
        msgs = sorted(
            grouped[key],
            key=lambda m: (str(m.get("timestamp_utc", "")), str(m.get("message_id", ""))),
        )
        threads.append(msgs)
    return threads


def _format_slack_line(
    msg: dict[str, Any],
    users_by_id: dict[str, dict[str, Any]],
) -> str:
    """Format one Slack message with its exact message_id, timestamp, and author."""
    user = users_by_id.get(str(msg.get("user_id", "")), {})
    author_name = user.get("name") or msg.get("emp_id") or msg.get("user_id") or "Unknown"
    emp_id = msg.get("emp_id") or user.get("emp_id") or ""
    author_tag = f"{author_name} ({emp_id})" if emp_id else author_name
    text = " ".join(str(msg.get("text", "")).splitlines()).strip()
    return f"[{msg['message_id']} | {msg.get('timestamp_utc', '')} | {author_tag}]: {text}"


def _build_slack_window_document(
    window_msgs: list[dict[str, Any]],
    lines: list[str],
    *,
    channel_meta: dict[str, Any],
    users_by_id: dict[str, dict[str, Any]],
    window_index: int,
) -> Document:
    """Create a Document chunk from a window of Slack messages inside a single thread."""
    channel_id = str(channel_meta["channel_id"])
    channel_name = str(channel_meta.get("channel_name", channel_id))
    thread_ts = str(window_msgs[0]["thread_ts"])
    primary_msg_id = str(window_msgs[0]["message_id"])
    message_ids = [str(m["message_id"]) for m in window_msgs]
    emp_ids = sorted({str(m["emp_id"]) for m in window_msgs if m.get("emp_id")})
    member_emp_ids = _resolve_channel_member_emp_ids(channel_meta, users_by_id)
    policy = get_slack_channel_policy(channel_id, member_emp_ids=member_emp_ids)

    header = f"[SLACK: {channel_name} | Thread: {thread_ts}]"
    content = f"{header}\n" + "\n".join(lines)
    source_id = f"{channel_id}::{thread_ts}"

    metadata = build_chunk_metadata(
        source_type="slack",
        source_id=source_id,
        chunk_index=window_index,
        title=f"Slack {channel_name} ({primary_msg_id})",
        citation_tag=f"[SLACK: {primary_msg_id}]",
        participant_emp_ids=",".join(emp_ids),
        **policy_to_metadata_kwargs(policy),
        extra={
            "channel_id": channel_id,
            "channel_name": channel_name,
            "is_private": bool(channel_meta.get("is_private", False)),
            "thread_ts": thread_ts,
            "primary_message_id": primary_msg_id,
            "message_ids": ",".join(message_ids),
            "timestamp_start": str(window_msgs[0].get("timestamp_utc", "")),
            "timestamp_end": str(window_msgs[-1].get("timestamp_utc", "")),
            "message_count": len(window_msgs),
        },
    )
    return Document(page_content=content, metadata=metadata)


def chunk_slack_thread(
    thread_msgs: list[dict[str, Any]],
    channel_meta: dict[str, Any],
    users_by_id: dict[str, dict[str, Any]],
    *,
    max_window_chars: int = settings.slack_window_max_chars,
) -> list[Document]:
    """Chunk one Slack thread into coherent, bounded message windows."""
    if not thread_msgs:
        return []

    channel_name = str(channel_meta.get("channel_name", channel_meta["channel_id"]))
    thread_ts = str(thread_msgs[0]["thread_ts"])
    header = f"[SLACK: {channel_name} | Thread: {thread_ts}]"
    body_budget = max(250, max_window_chars - len(header) - 1)

    formatted_pairs = [(msg, _format_slack_line(msg, users_by_id)) for msg in thread_msgs]

    # Single oversized message fallback: split cleanly using shared text splitter
    if len(formatted_pairs) == 1 and len(formatted_pairs[0][1]) > body_budget:
        single_msg, single_line = formatted_pairs[0]
        parts = split_text_with_prefix(
            single_line,
            header,
            chunk_size=max_window_chars,
            chunk_overlap=settings.chunk_overlap_chars,
        )
        docs: list[Document] = []
        channel_id = str(channel_meta["channel_id"])
        member_emp_ids = _resolve_channel_member_emp_ids(channel_meta, users_by_id)
        policy = get_slack_channel_policy(channel_id, member_emp_ids=member_emp_ids)
        for idx, text in enumerate(parts):
            msg_id = str(single_msg["message_id"])
            metadata = build_chunk_metadata(
                source_type="slack",
                source_id=f"{channel_id}::{thread_ts}",
                chunk_index=idx,
                title=f"Slack {channel_name} ({msg_id})",
                citation_tag=f"[SLACK: {msg_id}]",
                participant_emp_ids=str(single_msg.get("emp_id", "")),
                **policy_to_metadata_kwargs(policy),
                extra={
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "is_private": bool(channel_meta.get("is_private", False)),
                    "thread_ts": thread_ts,
                    "primary_message_id": msg_id,
                    "message_ids": msg_id,
                    "timestamp_start": str(single_msg.get("timestamp_utc", "")),
                    "timestamp_end": str(single_msg.get("timestamp_utc", "")),
                    "message_count": 1,
                },
            )
            docs.append(Document(page_content=text, metadata=metadata))
        return docs

    chunks: list[Document] = []
    window_msgs: list[dict[str, Any]] = []
    window_lines: list[str] = []
    current_len = 0

    for msg, line in formatted_pairs:
        line_cost = len(line) + (1 if window_lines else 0)
        if window_lines and current_len + line_cost > body_budget:
            chunks.append(
                _build_slack_window_document(
                    window_msgs,
                    window_lines,
                    channel_meta=channel_meta,
                    users_by_id=users_by_id,
                    window_index=len(chunks),
                )
            )
            # 1-message overlap for conversational continuity when splitting a thread
            last_msg = window_msgs[-1]
            last_line = window_lines[-1]
            if len(last_line) + 1 + len(line) <= body_budget:
                window_msgs = [last_msg]
                window_lines = [last_line]
                current_len = len(last_line)
            else:
                window_msgs = []
                window_lines = []
                current_len = 0

        window_msgs.append(msg)
        window_lines.append(line)
        current_len += len(line) + (1 if len(window_lines) > 1 else 0)

    if window_msgs:
        chunks.append(
            _build_slack_window_document(
                window_msgs,
                window_lines,
                channel_meta=channel_meta,
                users_by_id=users_by_id,
                window_index=len(chunks),
            )
        )

    return chunks


def load_and_chunk_slack(
    slack_dir: Path | None = None,
    *,
    max_window_chars: int = settings.slack_window_max_chars,
) -> list[Document]:
    """Load Slack channels, users, and messages and return thread-window chunks."""
    target_dir = slack_dir or settings.slack_dir
    channels_path = target_dir / "channels.json"
    users_path = target_dir / "users.json"
    messages_path = target_dir / "messages.json"

    for path in (channels_path, users_path, messages_path):
        if not path.exists():
            raise FileNotFoundError(f"Required Slack file not found: {path}")

    channels = json.loads(channels_path.read_text(encoding="utf-8"))
    users = json.loads(users_path.read_text(encoding="utf-8"))
    messages = json.loads(messages_path.read_text(encoding="utf-8"))

    channels_by_id = {str(ch["channel_id"]): ch for ch in channels}
    users_by_id = {str(u["user_id"]): u for u in users}

    all_chunks: list[Document] = []
    for thread_msgs in group_slack_threads(messages):
        channel_id = str(thread_msgs[0]["channel_id"])
        channel_meta = channels_by_id.get(channel_id)
        if channel_meta is None:
            raise ValueError(f"Unknown channel_id '{channel_id}' in Slack messages")
        all_chunks.extend(
            chunk_slack_thread(
                thread_msgs,
                channel_meta,
                users_by_id,
                max_window_chars=max_window_chars,
            )
        )
    return all_chunks
