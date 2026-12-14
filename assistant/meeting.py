"""Load the resume and the job description for one meeting."""

from __future__ import annotations

from pathlib import Path

from assistant.ingest import claims_from_job, claims_from_resume
from assistant.load import ROOT, Claim

MEETING = ROOT / "meeting"
_EXTS = (".pdf", ".docx", ".md", ".txt")


def find_named(folder: Path, stem: str) -> Path | None:
    for ext in _EXTS:
        path = folder / f"{stem}{ext}"
        if path.is_file():
            return path
    matches = [path for path in folder.glob(f"{stem}.*") if path.suffix.lower() in _EXTS and path.is_file()]
    return matches[0] if matches else None


def meeting_paths() -> tuple[Path | None, Path | None]:
    if not MEETING.is_dir():
        return None, None
    return find_named(MEETING, "resume"), find_named(MEETING, "job")


def load_meeting(resume: Path, job: Path | None = None) -> list[Claim]:
    if not resume.is_file():
        raise FileNotFoundError(f"Resume not found: {resume}")
    claims = claims_from_resume(resume)
    if job is not None:
        if not job.is_file():
            raise FileNotFoundError(f"Job description not found: {job}")
        claims = claims + claims_from_job(job)
    return claims
