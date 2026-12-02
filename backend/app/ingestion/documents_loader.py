"""Format-specific document loaders and chunkers for PDF, DOCX, Markdown, and TXT."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

import pymupdf
from docx import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from langchain_core.documents import Document

from app.config import settings
from app.ingestion.policy_registry import get_document_policy, policy_to_metadata_kwargs
from app.ingestion.schema import (
    build_chunk_metadata,
    slugify_section,
    split_text_with_prefix,
)

PDF_HEADER_LINE_RE = re.compile(r"^MWI Pvt\. Ltd\.\s*\|.*$", re.IGNORECASE)
PDF_FOOTER_LINE_RE = re.compile(
    r"^(?:Effective:\s*\d{4}-\d{2}-\d{2}\s*\|.*|Page\s+\d+\s+of\s+\d+)$",
    re.IGNORECASE,
)
KV_BOLD_RE = re.compile(r"^\*\*(.+?):\*\*\s*(.+)$")
KV_COLON_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 /&()-]{1,30})\s*:\s*(.+)$")


def _clean_lines(text: str) -> str:
    """Normalize line breaks and collapse excessive blank lines."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").splitlines()]
    collapsed: list[str] = []
    blank_run = 0
    for line in lines:
        if line.strip():
            collapsed.append(line)
            blank_run = 0
        else:
            blank_run += 1
            if blank_run <= 1:
                collapsed.append("")
    return "\n".join(collapsed).strip()


def _extract_pdf_header_metadata(page1_text: str) -> dict[str, str]:
    """Extract Document ID, Version, Effective Date, Classification, Owner from PDF page 1."""
    lines = [line.strip() for line in page1_text.splitlines() if line.strip()]
    meta = {
        "doc_id": "",
        "version": "",
        "effective_date": "",
        "classification": "",
        "owner": "",
    }

    # Top running header format: "MWI Pvt. Ltd. | HR-HBK-2026 (v2026.2) Internal - All Employees"
    if lines:
        top_match = re.match(
            r"^MWI Pvt\. Ltd\.\s*\|\s*(\S+)\s*\((.+)\)\s*(.*)$",
            lines[0],
        )
        if top_match:
            meta["doc_id"] = top_match.group(1).strip()
            meta["version"] = top_match.group(2).strip()
            classification = top_match.group(3).strip()
            if classification:
                meta["classification"] = classification

    label_map = {
        "document id": "doc_id",
        "version": "version",
        "effective date": "effective_date",
        "classification": "classification",
        "document owner": "owner",
    }
    for idx, line in enumerate(lines):
        key = label_map.get(line.lower())
        if not key and idx + 1 < len(lines):
            combined_label = f"{line} {lines[idx + 1]}".lower()
            key = label_map.get(combined_label)
            if key and idx + 2 < len(lines) and not meta[key]:
                meta[key] = lines[idx + 2]
                continue
        if key and idx + 1 < len(lines) and not meta[key]:
            meta[key] = lines[idx + 1]

    return meta


def _strip_pdf_boilerplate(page_text: str, classification: str = "") -> str:
    """Remove repeating PDF running header/footer lines while preserving body text."""
    lines = page_text.splitlines()
    kept: list[str] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if PDF_HEADER_LINE_RE.match(stripped) or PDF_FOOTER_LINE_RE.match(stripped):
            continue
        # Strip standalone top-right classification repeat only in the top header zone
        if idx < 6 and classification and stripped.lower() == classification.lower():
            continue
        kept.append(line)
    return _clean_lines("\n".join(kept))


def chunk_pdf_file(
    path: Path,
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Parse a PDF page-by-page and split into chunks preserving exact #pX provenance."""
    chunks: list[Document] = []
    chunk_counter = 0

    with pymupdf.open(path) as pdf:
        if pdf.page_count == 0:
            return []
        doc_meta = _extract_pdf_header_metadata(pdf[0].get_text("text"))
        classification = doc_meta["classification"] or "Unclassified"
        title = path.stem.replace("_", " ")

        for page_idx in range(pdf.page_count):
            page_num = page_idx + 1
            cleaned = _strip_pdf_boilerplate(
                pdf[page_idx].get_text("text"),
                classification=doc_meta["classification"],
            )
            if not cleaned:
                continue

            prefix = f"[DOC: {path.name} | p{page_num} | {classification}]"
            texts = split_text_with_prefix(
                cleaned,
                prefix,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            policy = get_document_policy(path.name)
            for chunk_text in texts:
                metadata = build_chunk_metadata(
                    source_type="document",
                    source_id=path.name,
                    chunk_index=chunk_counter,
                    title=title,
                    citation_tag=f"[DOC: {path.name}#p{page_num}]",
                    **policy_to_metadata_kwargs(policy),
                    extra={
                        "file_format": "pdf",
                        "page_number": page_num,
                        "total_pages": pdf.page_count,
                        "doc_id": doc_meta["doc_id"],
                        "version": doc_meta["version"],
                        "effective_date": doc_meta["effective_date"],
                        "classification": doc_meta["classification"],
                        "owner": doc_meta["owner"],
                    },
                )
                chunks.append(Document(page_content=chunk_text, metadata=metadata))
                chunk_counter += 1

    return chunks


def _table_to_markdown(table: Table) -> str:
    """Serialize a python-docx Table into clean Markdown pipe rows."""
    rows_md: list[str] = []
    for row_idx, row in enumerate(table.rows):
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        if not any(cells):
            continue
        rows_md.append("| " + " | ".join(cells) + " |")
        if row_idx == 0:
            rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
    return "\n".join(rows_md)


def _iter_docx_blocks(doc: DocxDocument) -> Iterable[Paragraph | Table]:
    """Yield Paragraph and Table objects in document order."""
    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def _extract_docx_header_table(table: Table) -> dict[str, str]:
    """Extract Document ID, Version, Effective Date, Classification, Owner from metadata table."""
    meta = {
        "doc_id": "",
        "version": "",
        "effective_date": "",
        "classification": "",
        "owner": "",
    }
    label_map = {
        "document id": "doc_id",
        "version": "version",
        "effective date": "effective_date",
        "classification": "classification",
        "owner": "owner",
        "document owner": "owner",
    }
    for row in table.rows:
        cells = [" ".join(c.text.split()) for c in row.cells]
        for idx in range(0, len(cells) - 1):
            key = label_map.get(cells[idx].lower())
            if key and not meta[key]:
                meta[key] = cells[idx + 1]
    return meta


def _emit_section_chunks(
    *,
    filename: str,
    title: str,
    file_format: str,
    doc_meta: dict[str, str],
    sections: list[tuple[str, str]],
    chunk_size: int,
    chunk_overlap: int,
) -> list[Document]:
    """Shared helper to chunk (section_title, section_body) pairs for DOCX, MD, and TXT."""
    chunks: list[Document] = []
    chunk_counter = 0
    classification = doc_meta.get("classification") or "Unclassified"

    for section_title, body in sections:
        cleaned = _clean_lines(body)
        if not cleaned:
            continue

        sec_slug = slugify_section(section_title)
        prefix = f"[DOC: {filename} | {section_title} | {classification}]"
        texts = split_text_with_prefix(
            cleaned,
            prefix,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        policy = get_document_policy(filename)
        for chunk_text in texts:
            metadata = build_chunk_metadata(
                source_type="document",
                source_id=filename,
                chunk_index=chunk_counter,
                title=title,
                citation_tag=f"[DOC: {filename}#{sec_slug}]",
                **policy_to_metadata_kwargs(policy),
                extra={
                    "file_format": file_format,
                    "section_title": section_title,
                    "section_slug": sec_slug,
                    "doc_id": doc_meta.get("doc_id", ""),
                    "version": doc_meta.get("version", ""),
                    "effective_date": doc_meta.get("effective_date", ""),
                    "classification": doc_meta.get("classification", ""),
                    "owner": doc_meta.get("owner", ""),
                },
            )
            chunks.append(Document(page_content=chunk_text, metadata=metadata))
            chunk_counter += 1

    return chunks


def chunk_docx_file(
    path: Path,
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Parse a DOCX file in block order, separating header metadata and sectioning by headings."""
    docx_obj = DocxDocument(str(path))
    doc_meta = {
        "doc_id": "",
        "version": "",
        "effective_date": "",
        "classification": "",
        "owner": "",
    }
    sections: list[tuple[str, str]] = []
    current_title = "Header & Overview"
    current_lines: list[str] = []
    heading_re = re.compile(r"^\d+\.\s+\S+")

    parsed_header_table = False
    for block in _iter_docx_blocks(docx_obj):
        if isinstance(block, Table):
            if not parsed_header_table:
                extracted = _extract_docx_header_table(block)
                if any(extracted.values()):
                    doc_meta.update(extracted)
                    parsed_header_table = True
            table_md = _table_to_markdown(block)
            if table_md:
                current_lines.append(table_md)
        else:
            text = block.text.strip()
            if not text:
                continue
            style_name = (block.style.name or "").lower() if block.style else ""
            is_heading = style_name.startswith("heading") or bool(heading_re.match(text))
            if is_heading and current_lines:
                sections.append((current_title, "\n\n".join(current_lines)))
                current_title = text
                current_lines = []
            elif is_heading:
                current_title = text
            else:
                current_lines.append(text)

    if current_lines:
        sections.append((current_title, "\n\n".join(current_lines)))

    return _emit_section_chunks(
        filename=path.name,
        title=path.stem.replace("_", " "),
        file_format="docx",
        doc_meta=doc_meta,
        sections=sections,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def chunk_markdown_file(
    path: Path,
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Parse a Markdown file into heading-scoped sections and split into chunks."""
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    doc_meta = {
        "doc_id": "",
        "version": "",
        "effective_date": "",
        "classification": "Internal",
        "owner": "",
    }
    label_map = {
        "document id": "doc_id",
        "version": "version",
        "effective date": "effective_date",
        "owner": "owner",
    }

    sections: list[tuple[str, str]] = []
    current_title = "Overview"
    current_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        kv_match = KV_BOLD_RE.match(stripped)
        if kv_match and not sections:
            key = label_map.get(kv_match.group(1).strip().lower())
            if key:
                doc_meta[key] = kv_match.group(2).strip()

        heading_match = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()
            if level == 1 and not sections and not current_lines:
                current_title = "Overview"
                continue
            if level <= 2:
                if current_lines:
                    sections.append((current_title, "\n".join(current_lines)))
                    current_lines = []
                current_title = heading_text
                continue
        if stripped == "---":
            continue
        current_lines.append(line)

    if current_lines:
        sections.append((current_title, "\n".join(current_lines)))

    return _emit_section_chunks(
        filename=path.name,
        title=path.stem.replace("_", " "),
        file_format="md",
        doc_meta=doc_meta,
        sections=sections,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def chunk_text_file(
    path: Path,
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Parse a structured TXT file (release changelogs / directories) into sections."""
    lines = path.read_text(encoding="utf-8").splitlines()
    doc_meta = {
        "doc_id": "",
        "version": "",
        "effective_date": "",
        "classification": "Internal",
        "owner": "",
    }
    label_map = {
        "document id": "doc_id",
        "version": "version",
        "effective date": "effective_date",
        "maintainers": "owner",
        "custodian": "owner",
    }

    sections: list[tuple[str, str]] = []
    current_title = "Header"
    current_lines: list[str] = []
    dashed_rule_re = re.compile(r"^[-=]{12,}$")

    idx = 0
    while idx < len(lines):
        stripped = lines[idx].strip()
        kv_match = KV_COLON_RE.match(stripped)
        if kv_match and not sections:
            key = label_map.get(kv_match.group(1).strip().lower())
            if key and not doc_meta[key]:
                doc_meta[key] = kv_match.group(2).strip()

        # Pattern 1: "----...\nRELEASE v4.2.2 ...\n...----"
        if dashed_rule_re.match(stripped) and idx + 1 < len(lines):
            next_line = lines[idx + 1].strip()
            if next_line and not dashed_rule_re.match(next_line) and not KV_COLON_RE.match(next_line):
                if current_lines:
                    sections.append((current_title, "\n".join(current_lines)))
                    current_lines = []
                current_title = next_line
                idx += 2
                continue
            idx += 1
            continue

        # Pattern 2: "1. OFFICIAL CORPORATE EMAIL ALIASES...\n----..."
        if (
            re.match(r"^\d+\.\s+\S+", stripped)
            and idx + 1 < len(lines)
            and dashed_rule_re.match(lines[idx + 1].strip())
        ):
            if current_lines:
                sections.append((current_title, "\n".join(current_lines)))
                current_lines = []
            current_title = stripped
            idx += 2
            continue

        current_lines.append(lines[idx])
        idx += 1

    if current_lines:
        sections.append((current_title, "\n".join(current_lines)))

    return _emit_section_chunks(
        filename=path.name,
        title=path.stem.replace("_", " "),
        file_format="txt",
        doc_meta=doc_meta,
        sections=sections,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def load_and_chunk_documents(
    documents_dir: Path | None = None,
    *,
    chunk_size: int = settings.chunk_size_chars,
    chunk_overlap: int = settings.chunk_overlap_chars,
) -> list[Document]:
    """Discover and chunk all PDF, DOCX, Markdown, and TXT files in documents_dir."""
    target_dir = documents_dir or settings.documents_dir
    if not target_dir.exists():
        raise FileNotFoundError(f"Documents directory not found: {target_dir}")

    handlers = {
        ".pdf": chunk_pdf_file,
        ".docx": chunk_docx_file,
        ".md": chunk_markdown_file,
        ".txt": chunk_text_file,
    }

    all_chunks: list[Document] = []
    for path in sorted(target_dir.iterdir()):
        if not path.is_file() or path.name.startswith("."):
            continue
        handler = handlers.get(path.suffix.lower())
        if handler is None:
            raise ValueError(f"Unsupported document format for {path.name}")
        all_chunks.extend(
            handler(path, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        )
    return all_chunks
