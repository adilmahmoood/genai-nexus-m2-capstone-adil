"""CLI to ask questions to the NFIT Campus Student Help Desk."""

from __future__ import annotations

import json
import sys

from helpdesk.pipeline import _get_index, ask


def _interactive_loop() -> int:
    _get_index()
    print("NFIT Help Desk ready. Type a question, or 'exit' to quit.")
    while True:
        try:
            question = input("\nQuestion: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            return 0

        result = ask(question)
        print(json.dumps(result, indent=2, ensure_ascii=False))


def main() -> int:
    if len(sys.argv) < 2:
        return _interactive_loop()

    question = " ".join(sys.argv[1:]).strip()
    result = ask(question)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
