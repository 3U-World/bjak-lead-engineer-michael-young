"""Optional OpenAI-compatible phrasing. The eval does not use this path."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from assistant.config import openai_settings
from assistant.load import Claim

SYSTEM = """You answer questions about one person's career.
Use only the claims in the user message. Cite a claim by writing its id in square brackets, for example [role.netflix].
Every sentence that states a fact must include one of those citations.
If the claims do not support an answer, say you do not have it in the knowledge base and do not add facts.
Do not invent employers, titles, dates, metrics, or projects.
If a claim is a conflict, quote both sides and do not pick one."""


class ModelError(Exception):
    """The model call failed or returned something the citation check will not accept."""


def _payload(question: str, claims: list[Claim], model: str) -> bytes:
    blocks = [f"[{claim.id}] ({claim.kind}) {claim.quote}" for claim in claims]
    user = "Question: " + question + "\n\nClaims:\n" + "\n".join(blocks)
    body = {
        "model": model,
        "temperature": 0,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user},
        ],
    }
    return json.dumps(body).encode("utf-8")


def phrase(question: str, claims: list[Claim]) -> str:
    settings = openai_settings()
    if not settings["api_key"]:
        raise ModelError("no API key")
    request = urllib.request.Request(
        settings["base_url"] + "/chat/completions",
        data=_payload(question, claims, settings["model"]),
        headers={
            "Authorization": "Bearer " + settings["api_key"],
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings["timeout"]) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ModelError("rate limited") from exc
        raise ModelError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ModelError("unavailable") from exc
    try:
        parsed = json.loads(raw)
        text = parsed["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise ModelError("unusable response") from exc
    if not isinstance(text, str) or not text.strip():
        raise ModelError("empty response")
    return text.strip()
