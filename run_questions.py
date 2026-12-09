"""Batch runner: reads a questions JSON file and writes a results JSON file."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from helpdesk.pipeline import ask


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python run_questions.py <questions.json> <results.json>", file=sys.stderr)
        return 1

    questions_path = Path(sys.argv[1])
    results_path = Path(sys.argv[2])

    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    results = []
    for item in questions:
        response = ask(item["question"])
        results.append(
            {
                "id": item["id"],
                "question": item["question"],
                "answer": response["answer"],
                "sources": response["sources"],
                "dont_know": response["dont_know"],
            }
        )

    results_path.parent.mkdir(parents=True, exist_ok=True)
    results_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
