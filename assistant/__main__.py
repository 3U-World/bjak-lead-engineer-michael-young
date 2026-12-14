"""CLI: python -m assistant \"question\""""

from __future__ import annotations

import argparse
import sys

from assistant.answer import answer
from assistant.load import by_id, load_claims


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Answer a question about the indexed CV. Sources are printed with the answer."
    )
    parser.add_argument("question", nargs="+", help="Question to ask")
    parser.add_argument(
        "--mode",
        choices=("extractive", "llm"),
        default=None,
        help="extractive quotes claims. llm phrases them if a key is set, and falls back to quotes.",
    )
    args = parser.parse_args(argv)
    result = answer(" ".join(args.question), mode=args.mode)
    claims = by_id(load_claims())

    print("Answer")
    print(result.answer)
    print()
    print("Sources")
    if not result.claim_ids:
        print("  (none)")
    for claim_id in result.claim_ids:
        claim = claims.get(claim_id)
        if claim is None:
            print(f"  - [{claim_id}] missing from the index")
            continue
        where = claim.employer or claim.kind
        print(f"  - [{claim.id}] {claim.source_file} · {where}")
    print()
    print("Path")
    print(f"  {result.path}")
    print("Fallback")
    print(f"  {result.fallback or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
