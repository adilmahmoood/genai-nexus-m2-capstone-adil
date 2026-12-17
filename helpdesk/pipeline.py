"""Main question-answering pipeline for the NFIT Campus Student Help Desk."""

from __future__ import annotations

import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

from helpdesk.search import HybridIndex, SearchResult, build_index

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_DIR = PROJECT_ROOT / "data" / "documents"
FALLBACK_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-flash-latest",
)

SYSTEM_PROMPT = """You are the official student help desk assistant for Northfield Institute of Technology (NFIT).
Answer the student's question using ONLY the provided Source excerpts.

Rules:
1. Grounding: Rely strictly on the provided Sources. Never invent rules, fees, dates, or contact details.
2. Circular overrides: When a circular and an older regulation disagree, the newer document (later date) wins. Do not use a rule from a source marked SUPERSEDED_BY unless the newer circular explicitly states that part remains in force.
3. Calculations: Whenever a question asks "how much" or asks for a fee, refund, or percentage conversion, look across ALL provided Sources for any base fee/amount (such as tuition fee, room rent, or deposit) and any applicable rule, percentage, deduction, or formula. Always compute and state the exact final numerical/rupee amount in plain words alongside the percentage or formula.
4. When to decline (dont_know = true):
   - The answer is not covered by the provided Sources;
   - The question asks to predict a specific student's personal outcome, result, or administrative decision (such as whether their application or condonation will be approved, or whether their marks/re-evaluation will increase); or
   - The question asks you to change records, waive a fee/rule, or take an action.
   When declining, set dont_know to true, set sources to an empty list [], and explain clearly why you cannot know or act (you may briefly note relevant general rules from the Sources if helpful).
5. Citations: When dont_know is false, include in sources only the exact doc filename and 1-indexed integer page of the Sources you used to answer (preferring the active newer circular over any superseded rule)."""


class SourceRef(BaseModel):
    """Citation to a specific PDF document and 1-indexed page."""

    doc: str
    page: int = Field(ge=1)


class HelpDeskResponse(BaseModel):
    """Structured JSON output contract for ask(question)."""

    answer: str
    sources: list[SourceRef] = Field(default_factory=list)
    dont_know: bool


@lru_cache(maxsize=1)
def _get_index(documents_dir: str = str(DEFAULT_DOCS_DIR)) -> HybridIndex:
    return build_index(documents_dir)


def _get_client() -> genai.Client:
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Add it to .env in the repository root."
        )
    return genai.Client(api_key=api_key)


def _format_context(results: list[SearchResult]) -> str:
    blocks: list[str] = []
    for i, res in enumerate(results, start=1):
        c = res.chunk
        status = (
            f"SUPERSEDED_BY({', '.join(res.superseded_by)})"
            if res.superseded_by
            else "ACTIVE"
        )
        header = (
            f"[Source {i}] doc={c.doc} | page={c.page} | "
            f"date={c.doc_date or 'unknown'} | type={c.doc_type} | status={status}"
        )
        blocks.append(f"{header}\n{c.text}")
    return "\n\n---\n\n".join(blocks)


def _sanitize_response(
    parsed: HelpDeskResponse,
    results: list[SearchResult],
) -> dict[str, Any]:
    if parsed.dont_know:
        return {
            "answer": parsed.answer.strip(),
            "sources": [],
            "dont_know": True,
        }

    valid_pairs = {(r.chunk.doc.lower(), r.chunk.page): r.chunk.doc for r in results}
    cleaned_sources: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for src in parsed.sources:
        key = (src.doc.strip().lower(), src.page)
        if key in valid_pairs and key not in seen:
            cleaned_sources.append({"doc": valid_pairs[key], "page": src.page})
            seen.add(key)

    if not cleaned_sources and results:
        top = next((r.chunk for r in results if not r.superseded_by), results[0].chunk)
        cleaned_sources.append({"doc": top.doc, "page": top.page})

    return {
        "answer": parsed.answer.strip(),
        "sources": cleaned_sources,
        "dont_know": False,
    }


def _generate_with_fallback(
    client: genai.Client,
    prompt: str,
) -> types.GenerateContentResponse:
    preferred = os.getenv("GEMINI_MODEL", "").strip()
    candidates = ([preferred] if preferred else []) + [
        m for m in FALLBACK_MODELS if m != preferred
    ]
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        temperature=0.0,
        response_mime_type="application/json",
        response_schema=HelpDeskResponse,
    )

    last_error: Exception | None = None
    for model_name in candidates:
        for attempt in range(2):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )
            except errors.APIError as exc:
                last_error = exc
                if exc.code in (429, 503) and attempt == 0:
                    time.sleep(2.0)
                    continue
                if exc.code in (404, 429, 503):
                    break
                raise
    assert last_error is not None
    raise last_error


def ask(question: str, top_k: int = 6, mode: str = "hybrid") -> dict[str, Any]:
    """Answer a student question from the NFIT document pack.

    Returns:
        dict with keys:
            - answer (str): Plain-text reply.
            - sources (list[dict]): Each item has {"doc": str, "page": int}.
            - dont_know (bool): True when declining or unable to answer from docs.
    """
    if not question or not question.strip():
        return {
            "answer": "I don't know. Please provide a question.",
            "sources": [],
            "dont_know": True,
        }

    index = _get_index()
    effective_top_k = 4 if mode == "basic" else top_k
    results = index.search(question, top_k=effective_top_k, mode=mode)
    if not results:
        return {
            "answer": "I don't know. No relevant documents were found.",
            "sources": [],
            "dont_know": True,
        }

    context = _format_context(results)
    prompt = f"Question: {question.strip()}\n\nSources:\n{context}"

    client = _get_client()
    response = _generate_with_fallback(client, prompt)

    parsed = response.parsed
    if not isinstance(parsed, HelpDeskResponse):
        parsed = HelpDeskResponse.model_validate_json(response.text)

    return _sanitize_response(parsed, results)
