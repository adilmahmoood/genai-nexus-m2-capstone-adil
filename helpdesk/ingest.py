"""PDF ingestion, table extraction, metadata parsing, and clause-aware chunking."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pdfplumber

FOOTER_RE = re.compile(
    r"^Northfield Institute of Technology is a fictional institute made for this course\..*$"
)
DATE_PATTERNS = [
    re.compile(r"Date:\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})"),
    re.compile(r"(?:Approved|Issued)[^.\n]*?\bon\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})"),
]
SUBCLAUSE_RE = re.compile(r"^(\d+\.\d+)\s+(.+)$")
SECTION_RE = re.compile(r"^(\d+)\.\s+(.+)$")
CLAUSE_REF_RE = re.compile(
    r"\bclauses?\s+(\d+\.\d+(?:\s*(?:,|and)\s*\d+\.\d+)*)", re.IGNORECASE
)
REPLACES_RE = re.compile(
    r"\breplaces?\s+(?:the\s+first\s+sentence\s+of\s+)?clauses?\s+"
    r"(\d+\.\d+(?:\s*(?:,|and)\s*\d+\.\d+)*)",
    re.IGNORECASE,
)
CLAUSE_NUM_RE = re.compile(r"\b\d+\.\d+\b")


@dataclass(frozen=True)
class Chunk:
    """A self-contained clause, section, or table chunk from an NFIT PDF."""

    chunk_id: str
    doc: str
    page: int
    doc_date: str
    doc_type: str
    section: str
    text: str
    clauses: tuple[str, ...] = field(default_factory=tuple)
    replaces: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "doc": self.doc,
            "page": self.page,
            "doc_date": self.doc_date,
            "doc_type": self.doc_type,
            "section": self.section,
            "text": self.text,
            "clauses": list(self.clauses),
            "replaces": list(self.replaces),
        }


def _clean_cell(cell: str | None) -> str:
    if not cell:
        return ""
    return " ".join(str(cell).split())


def _table_to_markdown(rows: list[list[str | None]]) -> str:
    """Format an extracted pdfplumber table as a compact Markdown table."""
    cleaned_rows = [[_clean_cell(c) for c in row] for row in rows if any(c for c in row)]
    if not cleaned_rows:
        return ""

    col_count = max(len(r) for r in cleaned_rows)
    padded = [r + [""] * (col_count - len(r)) for r in cleaned_rows]
    header = "| " + " | ".join(padded[0]) + " |"
    sep = "| " + " | ".join("---" for _ in range(col_count)) + " |"
    body = ["| " + " | ".join(r) + " |" for r in padded[1:]]
    return "\n".join([header, sep, *body])


def _clean_text_lines(raw_text: str | None) -> list[str]:
    if not raw_text:
        return []
    lines: list[str] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped or FOOTER_RE.match(stripped):
            continue
        lines.append(stripped)
    return lines


def _extract_page_segments(page: pdfplumber.page.Page) -> list[tuple[str, str]]:
    """Return ordered ('text' | 'table', content) segments for one PDF page."""
    tables = sorted(page.find_tables(), key=lambda t: t.bbox[1])
    if not tables:
        lines = _clean_text_lines(page.extract_text())
        return [("text", "\n".join(lines))] if lines else []

    segments: list[tuple[str, str]] = []
    cursor_y = 0.0
    pad = 1.5  # small margin so border lines don't clip adjacent text

    for table in tables:
        _, top, _, bottom = table.bbox
        if top - pad > cursor_y:
            above = page.crop((0, cursor_y, page.width, max(cursor_y, top - pad)))
            lines = _clean_text_lines(above.extract_text())
            if lines:
                segments.append(("text", "\n".join(lines)))

        md_table = _table_to_markdown(table.extract())
        if md_table:
            segments.append(("table", md_table))
        cursor_y = max(cursor_y, bottom + pad)

    if cursor_y < page.height:
        below = page.crop((0, cursor_y, page.width, page.height))
        lines = _clean_text_lines(below.extract_text())
        if lines:
            segments.append(("text", "\n".join(lines)))

    return segments


def _parse_doc_metadata(doc_name: str, first_page_text: str) -> tuple[str, str]:
    """Extract ISO doc_date (YYYY-MM-DD) and doc_type ('circular' | 'document')."""
    doc_date = ""
    for pattern in DATE_PATTERNS:
        match = pattern.search(first_page_text)
        if match:
            try:
                parsed = datetime.strptime(match.group(1), "%d %B %Y")
                doc_date = parsed.strftime("%Y-%m-%d")
                break
            except ValueError:
                continue

    is_circular = "circular" in doc_name.lower() or "Circular No." in first_page_text
    return doc_date, ("circular" if is_circular else "document")


def _extract_clause_tags(text: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Extract defined/referenced clause IDs and explicitly replaced clause IDs."""
    clauses: list[str] = []
    replaces: list[str] = []

    for line in text.splitlines():
        m = SUBCLAUSE_RE.match(line.strip())
        if m and m.group(1) not in clauses:
            clauses.append(m.group(1))

    for m in CLAUSE_REF_RE.finditer(text):
        for cid in CLAUSE_NUM_RE.findall(m.group(1)):
            if cid not in clauses:
                clauses.append(cid)

    for m in REPLACES_RE.finditer(text):
        for cid in CLAUSE_NUM_RE.findall(m.group(1)):
            if cid not in replaces:
                replaces.append(cid)

    return tuple(clauses), tuple(replaces)


def _is_heading_only(lines: list[str]) -> bool:
    return len(lines) == 1 and bool(SECTION_RE.match(lines[0]))


def _is_signature_only(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return (
        len(lines) <= 2
        and all("." not in ln for ln in lines)
        and any("Northfield Institute of Technology" in ln for ln in lines)
    )


def _flush_block(
    blocks: list[tuple[str, str]],
    section: str,
    lines: list[str],
) -> None:
    if _is_heading_only(lines):
        lines.clear()
        return
    content = "\n".join(lines).strip()
    if content and not _is_signature_only(content):
        blocks.append((section, content))
    lines.clear()


def _split_segments_into_blocks(
    segments: list[tuple[str, str]],
    doc_type: str,
    initial_section: str,
) -> tuple[list[tuple[str, str]], str]:
    """Group page text/table segments into whole clauses and intact section tables."""
    blocks: list[tuple[str, str]] = []
    current_section = initial_section
    current_lines: list[str] = []

    for kind, content in segments:
        if kind == "table":
            # Keep the table attached to its preceding section/intro lines.
            current_lines.append(content)
            _flush_block(blocks, current_section, current_lines)
            continue

        for line in content.splitlines():
            sub_m = SUBCLAUSE_RE.match(line)
            sec_m = SECTION_RE.match(line)

            if sub_m:
                _flush_block(blocks, current_section, current_lines)
                current_lines.append(line)
            elif sec_m:
                _flush_block(blocks, current_section, current_lines)
                if doc_type == "circular":
                    # Circular items ("1. Minimum attendance...") are standalone clauses.
                    current_section = f"Item {sec_m.group(1)}"
                else:
                    current_section = line
                current_lines.append(line)
            else:
                if (
                    doc_type == "circular"
                    and current_section.startswith("Item ")
                    and line.startswith(("Clauses ", "Dean ", "Controller "))
                ):
                    _flush_block(blocks, current_section, current_lines)
                    current_section = "Circular Notes"
                if (
                    doc_type == "circular"
                    and current_section == "Circular Notes"
                    and line in ("Dean (Academics)", "Controller of Examinations", "Northfield Institute of Technology")
                ):
                    continue
                current_lines.append(line)

    _flush_block(blocks, current_section, current_lines)
    return blocks, current_section


def ingest_pdf(pdf_path: Path) -> list[Chunk]:
    """Ingest a single PDF into clause- and table-aware Chunk objects."""
    chunks: list[Chunk] = []
    doc_name = pdf_path.name

    with pdfplumber.open(pdf_path) as pdf:
        if not pdf.pages:
            return chunks

        first_segments = _extract_page_segments(pdf.pages[0])
        first_text = "\n".join(seg for _, seg in first_segments)
        doc_date, doc_type = _parse_doc_metadata(doc_name, first_text)

        current_section = "Header"
        for page_idx, page in enumerate(pdf.pages, start=1):
            segments = first_segments if page_idx == 1 else _extract_page_segments(page)
            blocks, current_section = _split_segments_into_blocks(
                segments, doc_type=doc_type, initial_section=current_section
            )
            for block_idx, (section, text) in enumerate(blocks, start=1):
                clauses, replaces = _extract_clause_tags(text)
                if section and section not in ("Header", "Circular Notes") and not text.startswith(section):
                    full_text = f"[{section}]\n{text}"
                else:
                    full_text = text

                chunks.append(
                    Chunk(
                        chunk_id=f"{doc_name}:p{page_idx}:c{block_idx}",
                        doc=doc_name,
                        page=page_idx,
                        doc_date=doc_date,
                        doc_type=doc_type,
                        section=section,
                        text=full_text,
                        clauses=clauses,
                        replaces=replaces,
                    )
                )

    return chunks


def load_documents(documents_dir: str | Path = "data/documents") -> list[Chunk]:
    """Load and chunk all PDF documents in `documents_dir`."""
    root = Path(documents_dir)
    if not root.exists():
        raise FileNotFoundError(f"Documents directory not found: {root}")

    all_chunks: list[Chunk] = []
    for pdf_path in sorted(root.glob("*.pdf")):
        all_chunks.extend(ingest_pdf(pdf_path))
    return all_chunks
