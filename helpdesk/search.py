"""Hybrid search and circular-aware ranking over ingested NFIT chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from helpdesk.ingest import Chunk, load_documents

CLAUSE_QUERY_RE = re.compile(
    r"(?<!CGPA\s)(?<!SGPA\s)(?<!GPA\s)(?<!Rs\s)\b(\d+\.\d+)\b",
    re.IGNORECASE,
)
GPA_VALUE_RE = re.compile(r"\b(?:CGPA|SGPA|GPA)\s+(?:is|of|=)?\s*(\d+\.\d+)\b", re.IGNORECASE)
CIRCULAR_CODE_RE = re.compile(r"\b([A-Z]{2}-\d{2}[-/]\d{4})\b", re.IGNORECASE)
SEE_SECTION_RE = re.compile(r"\bsee\s+section\s+(\d+)\b", re.IGNORECASE)
SECTION_NUM_RE = re.compile(r"^(\d+)\.\s+")


@dataclass(frozen=True)
class SearchResult:
    """A ranked chunk with its retrieval score and override metadata."""

    chunk: Chunk
    score: float
    superseded_by: tuple[str, ...] = field(default_factory=tuple)


def _target_doc_hint(circular_chunks: list[Chunk]) -> str:
    """Infer which base document a circular amends from its header/text."""
    combined = " ".join(c.text for c in circular_chunks).lower()
    if "r2024" in combined or "academic regulations" in combined:
        return "academic_regulations"
    if "fee and refund" in combined:
        return "fee_and_refund"
    return ""


class HybridIndex:
    """Combines word TF-IDF, character n-gram TF-IDF, and exact clause/circular matching."""

    def __init__(self, chunks: list[Chunk]) -> None:
        if not chunks:
            raise ValueError("Cannot build search index from an empty chunk list.")
        self.chunks = chunks
        self._chunk_idx_by_id = {c.chunk_id: i for i, c in enumerate(chunks)}
        texts = [c.text for c in chunks]

        self._word_vec = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
        )
        self._word_matrix = self._word_vec.fit_transform(texts)

        self._char_vec = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
        )
        self._char_matrix = self._char_vec.fit_transform(texts)

        # Group chunks by doc so circular replacement hints can scope to the right document.
        chunks_by_doc: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            chunks_by_doc.setdefault(chunk.doc, []).append(chunk)
        doc_hint_by_doc = {
            doc: _target_doc_hint(doc_chunks) for doc, doc_chunks in chunks_by_doc.items()
        }

        # Map (target_hint, clause_id) -> superseding circular chunks.
        self._replaces_map: dict[tuple[str, str], list[Chunk]] = {}
        for chunk in chunks:
            hint = doc_hint_by_doc.get(chunk.doc, "")
            for cid in chunk.replaces:
                self._replaces_map.setdefault((hint, cid), []).append(chunk)

        # Map (doc, section_num) -> chunks in that section, and link "see section N" refs.
        self._cross_refs: dict[int, list[int]] = {}
        sec_chunks: dict[tuple[str, str], list[int]] = {}
        for idx, chunk in enumerate(chunks):
            m = SECTION_NUM_RE.match(chunk.section)
            if m:
                sec_chunks.setdefault((chunk.doc, m.group(1)), []).append(idx)

        for idx, chunk in enumerate(chunks):
            for sec_num in SEE_SECTION_RE.findall(chunk.text):
                for target_idx in sec_chunks.get((chunk.doc, sec_num), []):
                    if target_idx != idx:
                        self._cross_refs.setdefault(idx, []).append(target_idx)
                        self._cross_refs.setdefault(target_idx, []).append(idx)

    def _matching_replacements(self, chunk: Chunk) -> list[Chunk]:
        if chunk.doc_type == "circular":
            return []
        doc_lower = chunk.doc.lower()
        found: list[Chunk] = []
        for cid in chunk.clauses:
            for (hint, repl_cid), repl_chunks in self._replaces_map.items():
                if repl_cid != cid:
                    continue
                if hint and hint not in doc_lower:
                    continue
                for repl in repl_chunks:
                    if repl.doc_date > chunk.doc_date and repl not in found:
                        found.append(repl)
        return found

    def _exact_boost(self, query: str, chunk: Chunk) -> float:
        boost = 0.0
        gpa_vals = set(GPA_VALUE_RE.findall(query))
        query_clauses = set(CLAUSE_QUERY_RE.findall(query)) - gpa_vals

        if query_clauses:
            if query_clauses & set(chunk.replaces):
                boost += 1.35
            elif query_clauses & set(chunk.clauses):
                # Prefer chunks whose doc matches any circular override, or base clauses.
                boost += 1.00

        for code in CIRCULAR_CODE_RE.findall(query):
            norm_dash = code.upper().replace("/", "-")
            norm_slash = code.upper().replace("-", "/")
            haystack = f"{chunk.doc} {chunk.text}".upper()
            if norm_dash in haystack or norm_slash in haystack:
                boost += 0.85

        if chunk.doc_type == "circular":
            boost += 0.05
        return boost

    def search(self, query: str, top_k: int = 6, mode: str = "hybrid") -> list[SearchResult]:
        """Return top-k relevant chunks.

        mode='basic' uses word-only TF-IDF without clause boosts, circular override
        expansion, or cross-section linking (used as the experiment baseline).
        mode='hybrid' enables full hybrid scoring and circular/cross-ref expansion.
        """
        if not query or not query.strip():
            return []
        if mode not in ("hybrid", "basic"):
            raise ValueError(f"Unsupported search mode: {mode}")

        word_sims = cosine_similarity(
            self._word_vec.transform([query]), self._word_matrix
        ).ravel()

        if mode == "basic":
            ranked = sorted(
                ((idx, float(word_sims[idx])) for idx in range(len(self.chunks))),
                key=lambda item: item[1],
                reverse=True,
            )[:top_k]
            return [
                SearchResult(chunk=self.chunks[idx], score=round(score, 4))
                for idx, score in ranked
            ]

        char_sims = cosine_similarity(
            self._char_vec.transform([query]), self._char_matrix
        ).ravel()

        scores: list[tuple[int, float]] = []
        for idx, chunk in enumerate(self.chunks):
            lexical = 0.60 * float(word_sims[idx]) + 0.30 * float(char_sims[idx])
            total = lexical + self._exact_boost(query, chunk)
            scores.append((idx, total))

        scores.sort(key=lambda item: item[1], reverse=True)
        top_indices = [idx for idx, _ in scores[:top_k]]
        score_by_idx = dict(scores)

        selected_indices = list(top_indices)
        seen = set(selected_indices)

        # Pull in superseding circulars and explicit same-document section cross-references.
        for idx in top_indices:
            chunk = self.chunks[idx]
            for repl in self._matching_replacements(chunk):
                r_idx = self._chunk_idx_by_id[repl.chunk_id]
                if r_idx not in seen:
                    selected_indices.append(r_idx)
                    seen.add(r_idx)
            for ref_idx in self._cross_refs.get(idx, []):
                if ref_idx not in seen and score_by_idx[idx] >= 0.20:
                    selected_indices.append(ref_idx)
                    seen.add(ref_idx)

        results: list[SearchResult] = []
        for idx in selected_indices:
            chunk = self.chunks[idx]
            superseding = tuple(
                dict.fromkeys(r.doc for r in self._matching_replacements(chunk))
            )
            results.append(
                SearchResult(
                    chunk=chunk,
                    score=round(score_by_idx[idx], 4),
                    superseded_by=superseding,
                )
            )

        results.sort(
            key=lambda r: (
                0 if not r.superseded_by else -1,
                r.score,
                r.chunk.doc_date,
            ),
            reverse=True,
        )
        return results


def build_index(documents_dir: str = "data/documents") -> HybridIndex:
    """Convenience helper to load PDFs and build a HybridIndex."""
    return HybridIndex(load_documents(documents_dir))
