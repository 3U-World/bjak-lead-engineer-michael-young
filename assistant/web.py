"""Local page: python -m assistant.web"""

from __future__ import annotations

import argparse
import json
import re
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from assistant.answer import answer
from assistant.config import mode as env_mode, openai_settings
from assistant.load import ROOT, by_id, load_claims
from assistant.meeting import load_meeting, meeting_paths

PAGE = ROOT / "web" / "index.html"
MAX_BODY = 8_000_000


def load_corpus(resume: Path | None, job: Path | None):
    if resume is None and job is None:
        resume, job = meeting_paths()
    if job is not None and resume is None:
        raise ValueError("A job description needs a resume. The posting is not treated as experience.")
    if resume is not None:
        return load_meeting(resume, job), resume.name, job.name if job else None
    return load_claims(), "worked example", None


def ask_dict(question: str, resume: Path | None = None, job: Path | None = None) -> dict:
    question = " ".join(question.split())
    if not question:
        raise ValueError("Type a question.")
    claims, resume_name, job_name = load_corpus(resume, job)
    # Prefer a spoken LLM reply when a key is set; otherwise natural extractive prose.
    mode = "llm" if (env_mode() == "llm" or openai_settings()["api_key"]) else "extractive"
    result = answer(question, mode=mode, claims=claims)
    indexed = by_id(claims)
    sources = []
    for claim_id in result.claim_ids:
        claim = indexed.get(claim_id)
        if claim is None:
            continue
        sources.append(
            {
                "id": claim.id,
                "file": claim.source_file,
                "where": claim.employer or claim.kind,
                "kind": claim.kind,
                "quote": claim.quote,
            }
        )
    return {
        "answer": result.answer,
        "refused": result.refused,
        "conflict": result.conflict,
        "path": result.path,
        "fallback": result.fallback,
        "sources": sources,
        "loaded": {"resume": resume_name, "job": job_name},
    }


def parse_multipart(body: bytes, boundary: str) -> dict:
    marker = b"--" + boundary.encode("utf-8")
    fields: dict = {}
    for part in body.split(marker):
        if b"Content-Disposition" not in part:
            continue
        header, _, content = part.partition(b"\r\n\r\n")
        content = content.removesuffix(b"\r\n")
        if content.endswith(b"--"):
            content = content[:-2].rstrip(b"\r\n")
        text = header.decode("utf-8", errors="replace")
        name_match = re.search(r'name="([^"]+)"', text)
        if not name_match:
            continue
        file_match = re.search(r'filename="([^"]*)"', text)
        name = name_match.group(1)
        if file_match and file_match.group(1):
            fields[name] = (file_match.group(1), content)
        else:
            fields[name] = content.decode("utf-8", errors="replace").strip()
    return fields


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        print(f"[web] {self.address_string()} {fmt % args}")

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] in {"/", "/index.html"}:
            self._bytes(200, "text/html; charset=utf-8", PAGE.read_bytes())
            return
        self._bytes(404, "text/plain; charset=utf-8", b"not found")

    def do_POST(self) -> None:
        if self.path.split("?", 1)[0] != "/api/ask":
            self._bytes(404, "application/json", b'{"error":"not found"}')
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > MAX_BODY:
            self._json(400, {"error": "The upload is empty or larger than 8 MB."})
            return
        raw = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        try:
            payload = self._ask(raw, content_type)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        except OSError as exc:
            self._json(400, {"error": str(exc)})
            return
        self._json(200, payload)

    def _ask(self, raw: bytes, content_type: str) -> dict:
        resume_path: Path | None = None
        job_path: Path | None = None
        question = ""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            if content_type.startswith("application/json"):
                data = json.loads(raw.decode("utf-8"))
                question = str(data.get("question", ""))
            else:
                match = re.search(r"boundary=([^;]+)", content_type)
                if not match:
                    raise ValueError("Expected a form submission.")
                boundary = match.group(1).strip().strip('"')
                fields = parse_multipart(raw, boundary)
                question = str(fields.get("question", ""))
                resume_path = _save_upload(root, fields.get("resume"))
                job_path = _save_upload(root, fields.get("job"))
            return ask_dict(question, resume_path, job_path)

    def _json(self, status: int, payload: dict) -> None:
        self._bytes(status, "application/json; charset=utf-8", json.dumps(payload).encode("utf-8"))

    def _bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _save_upload(folder: Path, field) -> Path | None:
    if not isinstance(field, tuple):
        return None
    filename, content = field
    if not filename or not content:
        return None
    safe = Path(filename).name
    if not safe or safe in {".", ".."}:
        raise ValueError("The upload needs a file name.")
    path = folder / safe
    path.write_bytes(content)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Open the assistant in a browser on this machine.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Open http://127.0.0.1:{args.port}")
    print("Ctrl+C stops it. Resume and job files stay on this machine.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
