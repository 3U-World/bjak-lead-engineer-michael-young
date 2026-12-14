"""BM25 over claim text. Conflict notes are not in this corpus."""

from __future__ import annotations

import math
import re
from collections import Counter

from assistant.load import Claim

# Recruiter wording mapped onto words the CV actually uses.
# Kept closed on purpose: a missed synonym shows up in the eval.
ALIASES = {
    "current": ["present"],
    "currently": ["present"],
    "now": ["present"],
    "based": ["irvine"],
    "located": ["irvine"],
    "location": ["irvine"],
    "live": ["irvine"],
    "lives": ["irvine"],
    "city": ["irvine"],
    "study": ["university", "bachelor"],
    "studied": ["university", "bachelor"],
    "college": ["university"],
    "school": ["university"],
    "degree": ["bachelor"],
    "language": ["languages"],
    "languages": ["languages"],
    "testing": ["jest", "playwright"],
    "tests": ["jest", "playwright"],
    "certification": ["certified", "architect"],
    "certifications": ["certified", "architect"],
    "oncall": ["on-call"],
    "mentor": ["mentoring"],
    "mentoring": ["mentoring"],
}

STOP = {
    "a", "an", "the", "of", "and", "or", "to", "for", "in", "on", "at", "by",
    "with", "from", "your", "you", "do", "does", "did", "have", "has", "had",
    "what", "which", "who", "whom", "where", "when", "how", "is", "are", "was",
    "were", "be", "been", "being", "i", "me", "my", "we", "our", "that", "this",
    "it", "as", "about", "into", "over", "than", "then", "tell", "describe",
    "please", "can", "could", "would", "should", "there", "their", "they",
    "any", "some", "not", "no", "if", "so", "just", "also", "its", "me",
}

TOKEN = re.compile(r"\d+%|[a-z0-9]+(?:-[a-z0-9]+)+|[a-z0-9]+", re.I)
K1 = 1.2
B = 0.65


def tokenize(text: str, *, expand: bool = False) -> list[str]:
    tokens = [tok.lower() for tok in TOKEN.findall(text)]
    tokens = [tok for tok in tokens if tok not in STOP and len(tok) > 1]
    if not expand:
        return tokens
    extra: list[str] = []
    for tok in tokens:
        extra.extend(ALIASES.get(tok, []))
    return tokens + extra


def document_text(claim: Claim) -> str:
    """Bullets did not repeat the employer. Prepend that heading field for search only."""
    if claim.employer and claim.kind != "role":
        return f"{claim.employer} {claim.quote}"
    return claim.quote


def search(
    question: str,
    claims: list[Claim],
    limit: int = 8,
    kinds: set[str] | None = None,
) -> list[tuple[float, Claim]]:
    allowed = kinds or {"fact", "role"}
    corpus = [claim for claim in claims if claim.kind in allowed]
    docs = [tokenize(document_text(claim)) for claim in corpus]
    if not corpus:
        return []
    query = tokenize(question, expand=True)
    if not query:
        return []

    df: Counter[str] = Counter()
    for doc in docs:
        df.update(set(doc))
    avgdl = sum(len(doc) for doc in docs) / len(docs)
    n_docs = len(docs)
    scored: list[tuple[float, Claim]] = []
    for claim, doc in zip(corpus, docs):
        tf = Counter(doc)
        score = 0.0
        for term in set(query):
            freq = tf.get(term, 0)
            if not freq:
                continue
            idf = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + K1 * (1 - B + B * len(doc) / avgdl)
            score += idf * (freq * (K1 + 1)) / denom
        if score > 0:
            scored.append((score, claim))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return scored[:limit]
