"""Conflict and gap notes are included by trigger, not by similarity."""

from __future__ import annotations

import re

from assistant.load import Claim

# Each curator claim id must appear here. tests/test_corpus.py enforces that.
NOTE_TRIGGERS: list[tuple[str, re.Pattern[str]]] = [
    ("conflict.title", re.compile(r"\bstaff\b|\btitles\b", re.I)),
    ("conflict.fintech", re.compile(r"\bfintech\b|financial.services|\bbank\b|\bneobank\b", re.I)),
    ("gap.certs", re.compile(r"certif|solutions architect|\bcredential\b", re.I)),
    ("gap.asof", re.compile(r"how many years|how long|years of experience|\btenure\b", re.I)),
    ("gap.disney.april", re.compile(r"apr(?:il)? 2021|\boverlap\b|date gap|two disney", re.I)),
    (
        "gap.location",
        re.compile(r"\boffice\b|headquarters|on-?site|\bremote\b|los gatos", re.I),
    ),
    ("gap.linkedin", re.compile(r"linkedin", re.I)),
    ("gap.products", re.compile(r"what product|which product|product did you|internal system|what system", re.I)),
    ("gap.gcp", re.compile(r"google cloud|\bgcp\b", re.I)),
    ("gap.edu.timing", re.compile(r"graduat|before you started|while in school|degree before|degree finished", re.I)),
]


def triggered(question: str, claims: list[Claim]) -> list[Claim]:
    by_id = {claim.id: claim for claim in claims}
    found: list[Claim] = []
    for note_id, pattern in NOTE_TRIGGERS:
        if pattern.search(question) and note_id in by_id:
            found.append(by_id[note_id])
    return found
