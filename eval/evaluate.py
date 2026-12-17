"""Evaluation script for the NFIT Campus Student Help Desk."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from helpdesk.pipeline import ask


def normalise(text: str) -> str:
    text = str(text).lower()
    return re.sub(r"(?<=\d),(?=\d)", "", text)


def found(group: list[str], answer: str) -> bool:
    norm_answer = normalise(answer)
    return any(normalise(option) in norm_answer for option in group)


def source_ok(expected: list[dict[str, Any]], cited: list[dict[str, Any]] | None) -> bool:
    for exp in expected:
        for got in cited or []:
            doc_match = str(got.get("doc", "")).strip().lower() == exp["doc"].lower()
            page_match = exp.get("page") is None or got.get("page") == exp["page"]
            if doc_match and page_match:
                return True
    return False


def score_results(
    questions: list[dict[str, Any]],
    results: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    """Score predictions using the same 50-point rubric as data/score.py."""
    by_id = {r["id"]: r for r in results}
    rows: list[dict[str, Any]] = []

    for q in questions:
        r = by_id.get(q["id"], {"answer": "", "sources": [], "dont_know": False})
        row: dict[str, Any] = {
            "id": q["id"],
            "kind": q["kind"],
            "correct": None,
            "source": None,
            "declined": None,
        }
        if q["kind"] == "decline":
            row["declined"] = bool(r.get("dont_know"))
        else:
            row["correct"] = not r.get("dont_know") and all(
                found(group, r.get("answer", "")) for group in q["must_include"]
            )
            if q["kind"] in ("document", "mixed"):
                row["source"] = source_ok(q["sources"], r.get("sources"))
        rows.append(row)

    def share(key: str) -> float:
        vals = [row[key] for row in rows if row[key] is not None]
        return sum(bool(v) for v in vals) / len(vals) if vals else 0.0

    answerable = [q for q in questions if q["kind"] != "decline"]
    attempted = (
        sum(not by_id.get(q["id"], {}).get("dont_know", False) for q in answerable)
        / len(answerable)
        if answerable
        else 1.0
    )
    points = {
        "correct answers (30)": 30.0 * share("correct"),
        "right sources (10)": 10.0 * share("source"),
        "knows when to say no (10)": 10.0 * share("declined") * attempted,
    }
    points["total (50)"] = sum(points.values())
    return rows, points


def run_evaluation(
    questions_path: Path,
    mode: str = "hybrid",
    out_path: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    questions = json.loads(questions_path.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    for item in questions:
        res = ask(item["question"], mode=mode)
        results.append(
            {
                "id": item["id"],
                "question": item["question"],
                "answer": res["answer"],
                "sources": res["sources"],
                "dont_know": res["dont_know"],
            }
        )

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    return score_results(questions, results)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the NFIT Help Desk.")
    parser.add_argument(
        "--questions",
        default=str(PROJECT_ROOT / "eval" / "test_set.json"),
        help="Path to evaluation questions JSON.",
    )
    parser.add_argument(
        "--mode",
        choices=("hybrid", "basic", "compare"),
        default="hybrid",
        help="Retrieval mode to evaluate, or 'compare' for before-and-after.",
    )
    parser.add_argument("--out", default="", help="Optional path to save results JSON.")
    args = parser.parse_args()

    q_path = Path(args.questions)
    modes = ["basic", "hybrid"] if args.mode == "compare" else [args.mode]

    for mode in modes:
        print(f"\n=== Mode: {mode} ===")
        out_file = Path(args.out) if (args.out and args.mode != "compare") else None
        rows, points = run_evaluation(q_path, mode=mode, out_path=out_file)
        for row in rows:
            print(row)
        for name, val in points.items():
            print(f"{name}: {val:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
