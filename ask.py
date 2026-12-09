"""CLI to ask a single question to the NFIT Campus Student Help Desk."""

from __future__ import annotations

import json
import sys

from helpdesk.pipeline import ask


def main() -> int:
    if len(sys.argv) < 2:
        print('Usage: python ask.py "your question"', file=sys.stderr)
        return 1

    question = " ".join(sys.argv[1:]).strip()
    result = ask(question)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
