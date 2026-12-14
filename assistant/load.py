"""Load claim markers from sources/*.md. The files are the index."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
MARKER = re.compile(r"<!--\s*claim:\s*(.+?)\s*-->")


@dataclass(frozen=True)
class Claim:
    id: str
    kind: str
    source_file: str
    quote: str
    employer: str | None
    role_id: str | None
    parent_id: str | None


def _meta(raw: str) -> dict[str, str]:
    parts = [part.strip() for part in raw.split("|")]
    if not parts or not parts[0]:
        raise ValueError(f"claim marker missing id: {raw}")
    meta = {"id": parts[0]}
    for part in parts[1:]:
        if "=" not in part:
            raise ValueError(f"bad claim field '{part}' on {meta['id']}")
        key, value = part.split("=", 1)
        meta[key.strip()] = value.strip()
    return meta


def _file_claims(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    found = []
    index = 0
    try:
        rel = path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        rel = path.name
    while index < len(lines):
        match = MARKER.match(lines[index].strip())
        if not match:
            index += 1
            continue
        meta = _meta(match.group(1))
        index += 1
        buf: list[str] = []
        while index < len(lines):
            stripped = lines[index].strip()
            if stripped.startswith("<!--") or lines[index].startswith("#"):
                break
            buf.append(lines[index])
            index += 1
        quote = " ".join(piece.strip() for piece in buf if piece.strip())
        if not quote:
            raise ValueError(f"claim {meta['id']} in {rel} has no text")
        found.append({**meta, "quote": quote, "source_file": rel})
    return found


def load_claims() -> list[Claim]:
    raw: list[dict] = []
    for path in sorted(SOURCES.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        raw.extend(_file_claims(path))

    ids = [item["id"] for item in raw]
    duplicates = sorted({item_id for item_id in ids if ids.count(item_id) > 1})
    if duplicates:
        raise ValueError(f"duplicate claim ids: {duplicates}")

    roles = {
        item["role_id"]: item["id"]
        for item in raw
        if item.get("kind") == "role" and item.get("role_id")
    }
    claims: list[Claim] = []
    for item in raw:
        parent_id = None
        role_id = item.get("role_id")
        if item.get("kind") != "role" and role_id:
            parent_id = roles.get(role_id)
            if parent_id is None:
                raise ValueError(f"claim {item['id']} role_id {role_id} has no role claim")
        claims.append(
            Claim(
                id=item["id"],
                kind=item.get("kind", "fact"),
                source_file=item["source_file"],
                quote=item["quote"],
                employer=item.get("employer"),
                role_id=role_id,
                parent_id=parent_id,
            )
        )
    return claims


def by_id(claims: list[Claim] | None = None) -> dict[str, Claim]:
    return {claim.id: claim for claim in (claims if claims is not None else load_claims())}
