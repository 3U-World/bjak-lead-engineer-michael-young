"""CLI: python -m assistant \"question\""""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from assistant.answer import answer
from assistant.load import Claim, by_id, load_claims
from assistant.meeting import load_meeting, meeting_paths


def _corpus(args: argparse.Namespace) -> tuple[list[Claim], Path | None, Path | None]:
    resume = Path(args.resume) if args.resume else None
    job = Path(args.job) if args.job else None
    if resume is None and job is None:
        resume, job = meeting_paths()
    if job is not None and resume is None:
        raise SystemExit("A job description needs a resume. The posting is not treated as experience.")
    if resume is not None:
        return load_meeting(resume, job), resume, job
    return load_claims(), None, None


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description="Answer from a resume. A job description is context for the meeting, not experience."
    )
    parser.add_argument("question", nargs="+", help="Question to ask")
    parser.add_argument("--resume", help="Resume file (.pdf, .docx, .md, .txt) for this meeting")
    parser.add_argument("--job", help="Job description file for this meeting")
    parser.add_argument(
        "--mode",
        choices=("extractive", "llm"),
        default=None,
        help="extractive quotes claims. llm phrases them if a key is set, and falls back to quotes.",
    )
    args = parser.parse_args(argv)
    try:
        claims, resume, job = _corpus(args)
    except (FileNotFoundError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc
    if resume is not None:
        print("Meeting")
        print(f"  resume: {resume}")
        print(f"  job: {job or '(none)'}")
        print("  Job text is labeled as the posting and is not treated as experience.")
        print()
    result = answer(" ".join(args.question), mode=args.mode, claims=claims)
    indexed = by_id(claims)

    print("Answer")
    print(result.answer)
    print()
    print("Sources")
    if not result.claim_ids:
        print("  (none)")
    for claim_id in result.claim_ids:
        claim = indexed.get(claim_id)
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
