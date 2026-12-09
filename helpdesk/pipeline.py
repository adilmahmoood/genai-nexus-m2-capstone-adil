"""Main question-answering pipeline for the NFIT Campus Student Help Desk."""

from __future__ import annotations

from typing import Any


def ask(question: str) -> dict[str, Any]:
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

    # Pipeline stages (ingestion, hybrid search, Gemini grounded generation)
    # will be wired here in the upcoming steps.
    return {
        "answer": "I don't know. The help desk pipeline is not yet implemented.",
        "sources": [],
        "dont_know": True,
    }
