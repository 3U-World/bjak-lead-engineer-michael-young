"""Turn a resume or a job description into claims.

A resume can be text, Markdown, Word, or a PDF with a text layer.
Lines are quoted as written. A date heading becomes a role. Bullets under
it stay attached to that role. Nothing is added.

A job description becomes kind "job". Those claims are what the posting
asks for. They are not experience.
"""

from __future__ import annotations

import re
import zlib
from pathlib import Path

from assistant.load import Claim, _file_claims

MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
)
DATE_RANGE = re.compile(
    rf"(?:{MONTH}\.?\s+)?(?:19|20)\d{{2}}\s*(?:–|—|-|to)\s*"
    rf"(?:Present|Current|Now|{MONTH}\.?\s+(?:19|20)\d{{2}}|(?:19|20)\d{{2}})",
    re.I,
)
BULLET = re.compile(r"^\s*(?:[-*•●▪]|\d+[.)])\s+")
TITLE = re.compile(
    r"\b(engineer|manager|director|analyst|developer|designer|scientist|"
    r"consultant|architect|specialist|intern|officer|lead|founder)\b",
    re.I,
)
SECTION = re.compile(
    r"^(experience|work experience|work history|employment|professional experience|"
    r"education|skills|technical skills|projects|summary|professional summary|"
    r"profile|certifications|awards|publications)\s*:?\s*$",
    re.I,
)
FACT_SECTIONS = {"education", "skills", "projects", "certifications", "awards", "publications"}


def read_document(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return _docx_text(path)
    if suffix == ".pdf":
        return _pdf_text(path.read_bytes())
    if suffix in {".txt", ".md", ".markdown"}:
        return path.read_text(encoding="utf-8")
    raise ValueError(
        f"{path.name} is not a supported resume or job file. Use .pdf, .docx, .md, or .txt."
    )


def claims_from_resume(path: Path) -> list[Claim]:
    text = read_document(path)
    if "<!-- claim:" in text:
        return _marked(path)
    claims = _blocks_to_claims(text, path.name, kind_for_loose="fact")
    if not claims:
        raise ValueError(f"No text claims found in {path.name}.")
    return claims


def claims_from_job(path: Path) -> list[Claim]:
    text = read_document(path)
    claims = _blocks_to_claims(text, path.name, kind_for_loose="job", force_kind="job")
    if not claims:
        raise ValueError(f"No text claims found in {path.name}.")
    return claims


def _marked(path: Path) -> list[Claim]:
    """A file that already uses the claim markers in sources/."""
    raw = _file_claims(path)
    # Reuse the parent-linking rules from the packaged corpus loader by
    # writing through the same shape load_claims expects is unnecessary:
    # resolve parents here.
    roles = {
        item["role_id"]: item["id"]
        for item in raw
        if item.get("kind") == "role" and item.get("role_id")
    }
    claims: list[Claim] = []
    for item in raw:
        role_id = item.get("role_id")
        parent_id = None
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
    if not claims:
        raise ValueError(f"No claim markers in {path.name}.")
    return claims


def _section_name(line: str) -> str | None:
    match = SECTION.match(line.strip())
    if not match:
        return None
    name = match.group(1).lower()
    if name in {"experience", "work experience", "work history", "employment", "professional experience"}:
        return "experience"
    if name in {"skills", "technical skills"}:
        return "skills"
    if name in {"summary", "professional summary", "profile"}:
        return "summary"
    return name


def _is_marker(line: str) -> bool:
    stripped = line.strip()
    return stripped in {"-", "*", "•", "●", "▪"} or bool(BULLET.match(line))


def _is_location(line: str) -> bool:
    return bool(re.search(r"\b[A-Z]{2}\b(?:\s+\d{5})?$", line)) or bool(re.search(r"\b\d{5}\b", line))


def _strip_bullet(line: str) -> str:
    return BULLET.sub("", line).strip()


def _collect_bullet(lines: list[str], index: int) -> tuple[str, int]:
    """Join a wrapped bullet. PDF text often puts the marker on its own line."""
    first = lines[index].strip()
    parts = [] if first in {"-", "*", "•", "●", "▪"} else [_strip_bullet(lines[index])]
    index += 1
    while index < len(lines):
        line = lines[index]
        if _is_marker(line) or (_section_name(line) and len(line) < 80):
            break
        if _looks_like_role(lines, index):
            break
        parts.append(line)
        index += 1
    return " ".join(part for part in parts if part), index


def _looks_like_role(lines: list[str], index: int) -> bool:
    """A heading, not a wrapped sentence that happens to sit above a date."""
    if index >= len(lines) or _is_marker(lines[index]):
        return False
    line = lines[index]
    if len(line) > 60 or line[0].islower() or line.endswith((",", ".", ";")):
        return False
    for item in lines[index : index + 4]:
        if DATE_RANGE.search(item) and len(item) < 50:
            return True
        if len(item) > 60:
            break
    return False


def _collect_role(lines: list[str], index: int) -> tuple[list[str], int] | None:
    if not _looks_like_role(lines, index):
        return None
    chunk: list[str] = []
    saw_date = False
    after_date = 0
    while index < len(lines) and len(chunk) < 6:
        line = lines[index]
        if _is_marker(line) or (_section_name(line) and len(line) < 80):
            break
        if saw_date and (len(line) > 40 or line.endswith(".")):
            break
        if saw_date:
            after_date += 1
            if after_date > 2:
                break
        chunk.append(line)
        index += 1
        if DATE_RANGE.search(line):
            saw_date = True
    if not saw_date:
        return None
    return chunk, index


def _employer_from_window(window: list[str]) -> str | None:
    undated = [
        line.strip()
        for line in window
        if not DATE_RANGE.search(line) and not _is_location(line)
    ]
    non_titles = [line for line in undated if not TITLE.search(line)]
    if non_titles:
        return _clean_employer(non_titles[0])
    dated = next((line for line in window if DATE_RANGE.search(line)), "")
    span = DATE_RANGE.search(dated)
    before = dated[: span.start()].strip(" ,-|–—") if span else ""
    at = re.split(r"\bat\s+", before, flags=re.I)
    if len(at) > 1 and at[-1].strip():
        return _clean_employer(at[-1])
    if "," in before:
        tail = before.split(",")[-1].strip()
        if tail and not TITLE.search(tail):
            return _clean_employer(tail)
    return None


def _clean_employer(line: str) -> str:
    line = re.sub(r"\s+", " ", line).strip(" ,-|")
    # Drop a trailing location that is only a city and a state abbreviation.
    line = re.sub(r",?\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?,\s*[A-Z]{2}$", "", line).strip(" ,")
    return line


def _blocks_to_claims(
    text: str,
    source_name: str,
    *,
    kind_for_loose: str,
    force_kind: str | None = None,
) -> list[Claim]:
    lines = [_norm(line) for line in text.splitlines()]
    lines = [line for line in lines if line]
    claims: list[Claim] = []
    section = "preamble"
    role_index = 0
    bullet_index = 0
    loose_index = 0
    current: Claim | None = None

    def add_loose(quote: str) -> None:
        nonlocal loose_index
        loose_index += 1
        prefix = "j" if force_kind == "job" else "f"
        claims.append(
            Claim(
                id=f"{prefix}{loose_index}",
                kind=force_kind or kind_for_loose,
                source_file=source_name,
                quote=quote,
                employer=None,
                role_id=None,
                parent_id=None,
            )
        )

    index = 0
    while index < len(lines):
        line = lines[index]
        named = _section_name(line)
        if named and len(line) < 80:
            section = named
            if named in FACT_SECTIONS or named == "summary":
                current = None
            index += 1
            continue
        if _is_marker(line):
            quote, index = _collect_bullet(lines, index)
            if not quote:
                continue
            if force_kind == "job" or current is None or section in FACT_SECTIONS:
                add_loose(quote)
            else:
                bullet_index += 1
                claims.append(
                    Claim(
                        id=f"{current.id}.b{bullet_index}",
                        kind="fact",
                        source_file=source_name,
                        quote=quote,
                        employer=current.employer,
                        role_id=current.role_id,
                        parent_id=current.id,
                    )
                )
            continue

        role = None if force_kind == "job" or section in FACT_SECTIONS else _collect_role(lines, index)
        if role is not None:
            window, index = role
            role_index += 1
            bullet_index = 0
            employer = _employer_from_window(window)
            current = Claim(
                id=f"r{role_index}",
                kind="role",
                source_file=source_name,
                quote=" ".join(window),
                employer=employer,
                role_id=f"r{role_index}",
                parent_id=None,
            )
            claims.append(current)
            section = "experience"
            continue

        if force_kind == "job" and len(line) >= 20:
            add_loose(line)
        elif force_kind != "job" and (len(line) >= 20 or section == "preamble"):
            add_loose(line)
        index += 1
    return claims


def _norm(line: str) -> str:
    line = line.replace("\u00a0", " ").replace("\u2013", "-").replace("\u2014", "-")
    return re.sub(r"[ \t]+", " ", line).strip()


def _docx_text(path: Path) -> str:
    import zipfile
    from xml.etree import ElementTree as ET

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    with zipfile.ZipFile(path) as archive:
        root = ET.fromstring(archive.read("word/document.xml"))
    paragraphs = []
    for paragraph in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        texts = [node.text or "" for node in paragraph.iter(f"{{{ns['w']}}}t")]
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


def _pdf_unescape(raw: bytes) -> str:
    body = raw[1:-1] if raw.startswith(b"(") else raw
    out = bytearray()
    index = 0
    while index < len(body):
        char = body[index]
        if char == 0x5C and index + 1 < len(body):  # backslash
            nxt = body[index + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("("): 40, ord(")"): 41, ord("\\"): 92}
            out.append(mapping.get(nxt, nxt))
            index += 2
            continue
        out.append(char)
        index += 1
    return out.decode("latin-1", errors="ignore")


def _pdf_text(data: bytes) -> str:
    streams: list[bytes] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = match.group(1)
        decoded = raw
        for candidate in (raw, raw.strip(b"\r\n")):
            try:
                decoded = zlib.decompress(candidate)
                break
            except zlib.error:
                continue
        streams.append(decoded)
    blob = b"\n".join(streams) if streams else data
    pieces: list[str] = []
    for match in re.finditer(br"\((?:\\.|[^\\)])*\)", blob):
        text = _pdf_unescape(match.group(0)).strip()
        if text:
            pieces.append(text)
    text = "\n".join(pieces)
    if len(re.sub(r"\s+", "", text)) < 40:
        raise ValueError(
            "This PDF has no usable text layer. Export it to .docx or .txt and pass that instead."
        )
    return text
