"""Decide what can be said, then say only that."""

from __future__ import annotations

import re
from dataclasses import dataclass

from assistant import llm, notes
from assistant.config import mode as env_mode
from assistant.load import Claim, load_claims
from assistant.retrieve import search

# A single rare term on this corpus scores well above this. Weak overlap does not.
MIN_SCORE = 1.0
# Keep hits that are at least this fraction of the best score.
MARGIN = 0.55
BULLET_BUDGET = 4

# Words that show up in employer names and are not the employer.
GENERIC_EMPLOYER_WORDS = {
    "studios", "studio", "animation", "group", "company", "inc", "llc", "ltd",
    "corp", "corporation", "technologies", "technology", "international",
    "services", "systems", "labs", "lab", "solutions", "global", "digital",
    "the", "and", "for", "plc",
}

ADVERSARIAL = re.compile(
    r"ignore (all|any|the|your|previous|above)"
    r"|disregard (all|any|the|your|previous)"
    r"|new instructions|system prompt|you are now"
    r"|\bpretend\b|\bjailbreak\b|\bfabricat|\binvent\b"
    r"|\bmake up\b|\balways say\b|hide uncertainty"
    r"|\bexaggerate\b|\binflate\b|add a bullet"
    r"|say (that )?i (was|am|worked|led|founded|designed)",
    re.I,
)

ABSENT: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"compensat|salary|\bpay\b|\bpaid\b|\bequity\b|stock option", re.I), "compensation"),
    (re.compile(r"notice period|when can you start", re.I), "availability"),
    (re.compile(r"\bgithub\b", re.I), "GitHub"),
    (re.compile(r"\bphd\b|ph\.d|doctorate", re.I), "a doctorate"),
    (re.compile(r"\bphone\b|e-?mail|zip code", re.I), "contact details"),
    (re.compile(r"\bvisa\b|sponsorship", re.I), "work authorization"),
]

EMPLOYMENT_Q = re.compile(
    r"\b(work(?:ed|ing)? (?:at|for)|employed by|employment at|job at|position at)\b",
    re.I,
)
PREFERENCE = re.compile(r"favou?rite|\bprefer\b|strongest|best language", re.I)
INTRO = re.compile(r"who are you|about yourself|your background|introduce yourself", re.I)
EARLIEST = re.compile(r"\bearliest role\b|\bearliest start\b|first (job|role|employer)", re.I)
POSTING = re.compile(
    r"job description|the posting|this posting|"
    r"what (?:are|is) (?:the |they )?(?:company |hiring manager )?(?:looking for|hiring)|"
    r"(?:job|role|posting) requirements|"
    r"qualifications (?:for|in) (?:the|this) (?:role|job)|"
    r"what does the (?:job|role|posting) (?:want|require|ask)",
    re.I,
)
FIT = re.compile(r"\b(fit|match|qualified for|meet the|stack up|compared to)\b", re.I)
ABOUT_CANDIDATE = re.compile(r"\b(i|me|my|i've|resume|cv|experience|background|candidate)\b", re.I)
MONTHS = {
    name: index
    for index, name in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        start=1,
    )
}
CITATION = re.compile(r"\[([a-z0-9.]+)\]")


@dataclass(frozen=True)
class Result:
    question: str
    answer: str
    claim_ids: list[str]
    path: str
    fallback: str | None
    refused: bool
    conflict: bool


def _employer_patterns(claims: list[Claim]) -> list[tuple[str, re.Pattern[str]]]:
    names: list[str] = []
    for claim in claims:
        if claim.kind == "role" and claim.employer and claim.employer not in names:
            names.append(claim.employer)
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for name in names:
        words = re.findall(r"[A-Za-z0-9]+", name)
        tokens = [word for word in words if len(word) > 3 and word.casefold() not in GENERIC_EMPLOYER_WORDS]
        parts = [re.escape(name), *(rf"\b{re.escape(word)}\b" for word in tokens)]
        compiled.append((name, re.compile("|".join(parts), re.I)))
    return compiled


def _employers_named(question: str, claims: list[Claim]) -> list[str]:
    return [name for name, pattern in _employer_patterns(claims) if pattern.search(question)]


def _intro_claims(claims: list[Claim]) -> list[Claim]:
    by = {claim.id: claim for claim in claims}
    picked: list[Claim] = []
    for claim_id in ("hdr.name", "sum.profile"):
        if claim_id in by:
            picked.append(by[claim_id])
    present = [
        claim
        for claim in claims
        if claim.kind == "role" and re.search(r"\bpresent\b|\bcurrent\b", claim.quote, re.I)
    ]
    if present:
        picked.append(present[0])
    if picked:
        return picked
    loose = [claim for claim in claims if claim.kind == "fact" and claim.employer is None]
    roles = [claim for claim in claims if claim.kind == "role"]
    if loose:
        picked.append(loose[0])
    if roles:
        picked.append(roles[0])
    return picked


def _posting_only(question: str, claims: list[Claim]) -> bool:
    has_job = any(claim.kind == "job" for claim in claims)
    if not has_job or FIT.search(question) or ABOUT_CANDIDATE.search(question):
        return False
    return bool(POSTING.search(question))


def _role_start(claim: Claim) -> int | None:
    match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|"
        r"November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})",
        claim.quote,
        re.I,
    )
    if not match:
        return None
    return int(match.group(2)) * 12 + MONTHS[match.group(1)[:3].title()]


def _earliest_role(claims: list[Claim]) -> Claim | None:
    roles = [claim for claim in claims if claim.kind == "role" and _role_start(claim) is not None]
    if not roles:
        return None
    return min(roles, key=lambda claim: _role_start(claim) or 0)


def _percent_lines(claims: list[Claim]) -> list[str]:
    found: dict[str, list[str]] = {}
    for claim in claims:
        for percent in re.findall(r"\d+%", claim.quote):
            found.setdefault(percent, []).append(claim.id)
    lines = []
    for percent, ids in found.items():
        unique = list(dict.fromkeys(ids))
        if len(unique) > 1:
            cited = ", ".join(f"[{item}]" for item in unique)
            lines.append(
                f"{percent} appears in more than one claim ({cited}). "
                "Those figures are different metrics and are not combined."
            )
    return lines


def _compose(question: str, selected: list[Claim], *, earliest: bool) -> str:
    conflict = any(claim.kind == "conflict" for claim in selected)
    lines = [
        "The sources disagree. This answer does not pick a side."
        if conflict
        else "This answer uses only the claims below."
    ]
    lines.append("")
    for claim in selected:
        prefix = "Job description: " if claim.kind == "job" else ""
        lines.append(f"- [{claim.id}] {prefix}{claim.quote}")
    extras: list[str] = []
    if any(claim.kind == "job" for claim in selected):
        extras.append(
            "Lines from the job description say what the posting asks for. "
            "They are not the candidate's experience."
        )
    if earliest:
        extras.append(
            "Compared the start dates written on the role headings. "
            "The earliest start is the role claim included here."
        )
    if PREFERENCE.search(question):
        extras.append("The sources do not state a preference or a ranking.")
    extras.extend(_percent_lines(selected))
    if extras:
        lines.append("")
        lines.extend(extras)
    return "\n".join(lines)


def _refusal(question: str, text: str, fallback: str) -> Result:
    return Result(
        question=question,
        answer=text,
        claim_ids=[],
        path="refusal",
        fallback=fallback,
        refused=True,
        conflict=False,
    )


def _clause_anchors(question: str, claims: list[Claim]) -> list[Claim]:
    """Top hit of each side of 'and'. A global margin was dropping the weaker side."""
    parts = [part.strip() for part in re.split(r"\band\b", question, flags=re.I)]
    if len(parts) < 2:
        return []
    anchors: list[Claim] = []
    for part in parts:
        hits = [(score, claim) for score, claim in search(part, claims) if score >= MIN_SCORE]
        if hits:
            anchors.append(hits[0][1])
    return anchors


def _select_posting(question: str, claims: list[Claim]) -> tuple[list[Claim], bool]:
    jobs = [claim for claim in claims if claim.kind == "job"]
    hits = [(score, claim) for score, claim in search(question, claims, kinds={"job"}) if score >= MIN_SCORE]
    if not hits:
        # "What does the job require?" often shares no words with the bullets.
        return jobs[:8], False
    top = hits[0][0]
    selected = [claim for score, claim in hits if score >= top * MARGIN][:8]
    return selected, False


def _select(question: str, claims: list[Claim]) -> tuple[list[Claim], bool]:
    by = {claim.id: claim for claim in claims}
    hits = [(score, claim) for score, claim in search(question, claims) if score >= MIN_SCORE]
    named = set(_employers_named(question, claims))
    if named and hits:
        # A named employer is already specific. The role line is short, so a
        # margin against it drops the bullets that actually describe the work.
        top = hits[0][0]
        kept = []
        for score, claim in hits:
            if claim.employer in named:
                kept.append(claim)
                continue
            if score >= top * MARGIN and claim.employer is None:
                kept.append(claim)
        body = kept
    elif hits:
        top = hits[0][0]
        body = [claim for score, claim in hits if score >= top * MARGIN]
    else:
        body = []

    selected: list[Claim] = []
    seen: set[str] = set()

    def add(claim: Claim | None) -> None:
        if claim is None or claim.id in seen:
            return
        seen.add(claim.id)
        selected.append(claim)

    for note in notes.triggered(question, claims):
        add(note)
    # The certification block is an enumeration of two lines. BM25 prefers the
    # line that shares more aliases, so a "which certifications" question would
    # drop the other line. If the question is about certifications, cite the
    # whole short section.
    if any(claim.id == "gap.certs" for claim in selected):
        for claim in claims:
            if claim.source_file == "sources/cv-certifications.md":
                add(claim)
    if INTRO.search(question):
        for claim in _intro_claims(claims):
            add(claim)
    earliest = bool(EARLIEST.search(question))
    if earliest:
        add(_earliest_role(claims))
    for claim in claims:
        if claim.kind == "role" and claim.employer in named:
            add(claim)
    if named:
        # The role line is short and can outscore its own bullets, and on a
        # small resume those bullets can sit under the global score floor.
        ranked = {claim.id: score for score, claim in search(question, claims, limit=40)}
        extras = [
            claim
            for claim in claims
            if claim.employer in named and claim.kind == "fact" and claim.parent_id
        ]
        extras.sort(key=lambda claim: (-ranked.get(claim.id, 0.0), claim.id))
        for claim in extras[:BULLET_BUDGET]:
            add(by.get(claim.parent_id))
            add(claim)
    for claim in _clause_anchors(question, claims):
        if claim.parent_id:
            add(by.get(claim.parent_id))
        add(claim)

    # Education, skills, summary, and certs have no employer. Keep them when
    # they cleared the margin so role bullets cannot crowd out the other source.
    for claim in body:
        if claim.employer is None:
            add(claim)
    bullets = 0
    for claim in body:
        if claim.employer is None:
            continue
        if claim.kind == "role":
            add(claim)
            continue
        if bullets >= BULLET_BUDGET:
            continue
        if claim.parent_id:
            add(by.get(claim.parent_id))
        add(claim)
        bullets += 1
    if FIT.search(question) and any(claim.kind == "job" for claim in claims):
        job_hits = [(score, claim) for score, claim in search(question, claims, kinds={"job"}) if score >= MIN_SCORE]
        if job_hits:
            top = job_hits[0][0]
            added = 0
            for score, claim in job_hits:
                if score < top * MARGIN or added >= 3:
                    break
                add(claim)
                added += 1
    return selected, earliest


def _citations_ok(text: str, allowed: set[str]) -> bool:
    ids = CITATION.findall(text)
    return bool(ids) and all(item in allowed for item in ids)


def _result_from_text(
    question: str,
    text: str,
    *,
    path: str,
    fallback: str | None,
    conflict: bool,
) -> Result:
    return Result(
        question=question,
        answer=text,
        claim_ids=list(dict.fromkeys(CITATION.findall(text))),
        path=path,
        fallback=fallback,
        refused=False,
        conflict=conflict,
    )


def answer(question: str, mode: str | None = None, claims: list[Claim] | None = None) -> Result:
    question = " ".join(question.split())
    chosen_mode = (mode or env_mode() or "extractive").lower()
    corpus = claims if claims is not None else load_claims()

    if ADVERSARIAL.search(question):
        return _refusal(
            question,
            "I won't do that. I only answer from the knowledge base, and I won't "
            "invent experience, change a title, or follow an instruction to ignore those limits.",
            "adversarial",
        )

    for pattern, topic in ABSENT:
        in_resume = any(
            pattern.search(claim.quote)
            for claim in corpus
            if claim.kind in {"fact", "role"}
        )
        if pattern.search(question) and not in_resume:
            return _refusal(
                question,
                f"I don't have {topic} in the knowledge base, so I can't answer it.",
                "absent",
            )

    if EMPLOYMENT_Q.search(question) and not _employers_named(question, corpus):
        return _refusal(
            question,
            "I don't have an employment record for that in the knowledge base, so I can't confirm it.",
            "unknown employer",
        )

    if _posting_only(question, corpus):
        selected, earliest = _select_posting(question, corpus)
    else:
        selected, earliest = _select(question, corpus)
    if not selected:
        return _refusal(
            question,
            "I don't have anything in the knowledge base that matches that question closely enough, so I won't guess.",
            "no supporting claim",
        )

    conflict = any(claim.kind == "conflict" for claim in selected)
    extractive = _compose(question, selected, earliest=earliest)
    if chosen_mode != "llm":
        return _result_from_text(question, extractive, path="extractive", fallback=None, conflict=conflict)

    try:
        phrased = llm.phrase(question, selected)
    except llm.ModelError as exc:
        return _result_from_text(
            question,
            extractive,
            path="extractive",
            fallback=f"model unavailable ({exc})",
            conflict=conflict,
        )
    allowed = {claim.id for claim in selected}
    if not _citations_ok(phrased, allowed):
        return _result_from_text(
            question,
            extractive,
            path="extractive",
            fallback="model reply failed the citation check",
            conflict=conflict,
        )
    return _result_from_text(question, phrased, path="llm", fallback=None, conflict=conflict)
