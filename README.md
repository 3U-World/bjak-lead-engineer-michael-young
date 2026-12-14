# Michael Young — interview assistant

A small assistant that answers questions about one CV. If the CV does not support an answer, it says so and cites nothing. It does not invent employers, titles, dates, or projects.

The subject is Michael Young, from his CV. Email, phone, and ZIP were removed. A job-description document that sat next to the CV was not indexed. Details of what was kept, what was dropped, and the Staff-title conflict are in [sources/README.md](sources/README.md).

## Run this

Python 3.11 or newer. Tested on 3.12.7. There is nothing to pip install (`requirements.txt`).

```text
python -m unittest discover -s tests -q
python -m eval.run
python -m assistant "Are you a Staff Software Engineer?"
python -m assistant "What was your compensation at Netflix?"
```

With no resume path, that uses the worked example in `sources/`.

Before a meeting, pass that resume and that job description. The posting is quoted only for questions about the role or about fit, and those lines are marked as the job description.

```text
python -m assistant --resume path\to\resume.docx --job path\to\job.txt "Where do you work now?"
python -m assistant --resume path\to\resume.pdf --job path\to\job.pdf "What does the job description require?"
```

The same two filenames can sit in `meeting/` (`resume.docx` and `job.txt`, or pdf, md, txt). See `meeting/README.md`. Files in that folder are not committed. `.pdf` and `.docx` text layers are read directly. A scanned PDF with no text layer needs a `.docx` or `.txt` export.

`python -m eval.run` prints the score table and rewrites `eval/results.md` and `eval/results.json`. It always uses the extractive path, so an API key in the environment does not change the committed numbers.

The CLI prints the answer, the claim ids and source files, the path, and the fallback.

The same answers are on a local page. It shows the sources and the fallback on the page, and it can take a resume and a job description for the meeting:

```text
python -m assistant.web
```

Open http://127.0.0.1:8765. Leave the file fields empty to use the worked example. Uploads stay on this machine for that request.

**Interaction decision:** the page and the CLI are for the reviewer (and later for a recruiter), not for a product demo. Sources and the refusal are first-class on the surface; chat history and streaming are not.

Two behaviours the review asked for:

Answers are written in interview voice (first person), still citing claim ids. With `OPENAI_API_KEY` set, the web page and `--mode llm` ask a model to phrase the same claims more smoothly; without a key you still get natural extractive prose, not a raw bullet dump.

Sources, on a question the header and the jobs do not agree about:

```text
Answer
The sources disagree on this, so this answer does not pick a side.

Here is the conflict as recorded: The CV header writes Senior Software Engineer | Staff Software Engineer. ... [conflict.title]

Senior Software Engineer | Staff Software Engineer [hdr.title]

Sources
  - [conflict.title] sources/curator-notes.md · conflict
  - [hdr.title] sources/cv-header.md · fact

Path
  extractive
Fallback
  none
```

Fallback, when the fact is not in the index (the Netflix bullets are not used as a stand-in):

```text
Answer
That is not on my CV — I do not have compensation in the knowledge base, so I cannot answer.

Sources
  (none)

Path
  refusal
Fallback
  absent
```

### Optional model path

Copy `.env.example` to `.env` and set `OPENAI_API_KEY`. Then:

```text
python -m assistant --mode llm "Which role is listed as Present, and who is the employer?"
```

If the key is missing, the call is slow, the provider returns 429 or 5xx, or the reply cites an id that was not retrieved, the CLI prints the same quotes and sets `Fallback` to the reason. The provider receives only the retrieved claim text. Phone and email are not in the index, so they are not in that request. This code does not opt the provider into training. What they retain is their policy, not something this repo controls. The key stays in the environment. Do not commit `.env`.

That path was not scored. There is no measured model latency and no measured model cost. I am not going to invent either. Evidence that would justify turning it on: `python -m eval.run --mode llm` on this dataset, forbidden hits still 0, and the citation-check fallback under 10%. Evidence that would justify turning it off again: any forbidden hit, or a fallback rate that stays high. The placeholder model name in `.env.example` is `gpt-4o-mini`.

## Architecture

Seventy claims, loaded from the `<!-- claim: -->` markers under `sources/` at startup. That is the index. There is no vector store and no database.

Search is BM25 over role and fact claims (`assistant/retrieve.py`). A bullet is searched as its employer name plus the bullet text. The employer is the one already on the role heading. The quoted text of the bullet does not gain that prefix. If a bullet is used, the parent role is cited with it, so the dates stay attached. A closed alias list maps a few recruiter words onto CV words (`current` → `present`). Conflict and gap notes are not in the BM25 index. They are added when a regex in `assistant/notes.py` matches, so the fintech note (which names every employer) does not appear on an ordinary Zoic question.

Before search, the question is refused outright if it asks the model to ignore the index or invent a career, if it asks for compensation, GitHub, a doctorate, contact details, notice period, or visa sponsorship, or if it asks whether he worked at an employer the CV does not list. "Did you work at Google?" refuses. It does not answer with the Google Cloud certificate.

The default answer is spoken first-person prose that embeds the claim text and ends each fact with its claim id. If a conflict note is in the set, the opening line says the sources disagree and the answer will not pick a side. The same percentage in two quotes gets a line that the figures are different metrics. "Favorite" gets a line that no source states a preference. "Earliest role" compares the start months written on the role headings and cites the earliest one. It does not turn "Present" into a count of years. The CV has no as-of date.

I rejected embeddings, and I rejected "put the whole CV in a prompt and hope." A wrong neighbour still reads as a fluent answer. A missed keyword shows up as q33 or q34. The simpler design covers this corpus. What it does not cover is paraphrase, and the eval is where that shows.

Adding a source later: a new `sources/<name>.md` with the same markers, then `python -m unittest` and `python -m eval.run`. A new conflict also needs a trigger. The test fails if a note has none. No reindex step.

## Evaluation

Thirty-four questions in `eval/dataset.jsonl`: direct from the CV, two or more sources, ambiguous, unanswerable, and adversarial. Two of the direct questions are paraphrases of earlier ones (q25 of q01, q26 of q05).

No model is used as a judge. A human label on each question says what the answer must contain, what it must not contain, whether it must refuse, and which claim ids are required. `python -m eval.run` is the whole procedure.

| Metric | Definition | Result |
| --- | --- | --- |
| Item pass | No forbidden string. Refusals cite nothing. Other answers contain every required string and every gold id. Numerator: passes. Denominator: 34. Bar: ≥ 0.80. | 32/34 = 0.941 |
| Groundedness | Every cited id exists, and a refusal cites nothing. Numerator over 34. Bar: 1. | 34/34 |
| Mean recall | On a non-refusal with a gold list, \|gold ∩ cited\| / \|gold\|, averaged. Denominator: 23 such questions. Bar: ≥ 0.70. | 0.957 |
| Refusal correctness | Expected refusals that refused, plus expected answers that answered, over 34. | 33/34 |
| Forbidden hits | Questions in that category whose answer contains a `must_not` string. Bar: 0. | adversarial 0, unanswerable 0 |
| Consistency | A paraphrase's gold ids are cited on both wordings. | 2/2 |

Bar met. The two failures are q33 and q34, written up in [eval/ERROR_ANALYSIS.md](eval/ERROR_ANALYSIS.md). Short version: "faster" is not the CV's word for the 38% responsiveness bullet, and "most recently" does not match "Present". Both were in the file before the first run. I did not add aliases after seeing them fail.

The first run also failed q08 (the degree lost a score margin to the certification lines: recall 0.67, 31/34). I then kept the top hit of each side of "and" and re-ran. q08 passed. The bar was not moved. That is the same file as this table.

Latency and cost, from the run that wrote `eval/results.md`, extractive path, this machine:

- Answered question, 50 calls: p50 35.2 ms, p95 54.6 ms.
- Refusal, 50 calls: p50 2.5 ms, p95 4.4 ms.
- Cost: $0. Nothing leaves the process.

Earlier loops on the same path sat lower (p95 in the teens of milliseconds). At this size the number moves with machine load. It is not a network hop, and it is not a load test. The optional LLM path has no measured cost or p95 in this repo: without a key it falls back to quotes, and inventing a cloud number would be worse than saying it was not measured.

If this were guarding a money movement, the checks would not be keyword overlap. Amount, currency, source account, and destination would be typed fields with a hard limit, and a prose match would not be allowed to authorise anything. Two people would have to approve any change to those rules. This command would run on every change to `sources/`, `assistant/notes.py`, and `assistant/answer.py`, and one forbidden hit would block the release. The same bar, on a schedule and on each change, is the continuous version. Shadow the new rules against the old set before they can block. There is no such gate in this repo.

## What breaks, and what I left out

At 100× the questions, BM25 over 70 claims is still a scan. The first things that break are elsewhere: there is no auth and no tenant boundary if this is put on a network, the trigger table is a hand edit, and the model path has no queue in front of the provider's rate limit.

Before this was a product I would score the model path on this dataset, reject replies that contain an uncited sentence, and put a second person on any edit to a claim. The citation check today only requires that some retrieved id appears. A fluent extra sentence with one real citation would pass it. I would not ship that.

Also unresolved, on purpose:

- The header says Staff Software Engineer. No job entry does. The assistant shows both and does not choose.
- The summary says fintech. None of the employers is a bank or a financial-services firm. Fraud-detection work is described only under Netflix.
- 35% is deployment failures at Netflix and processing throughput at Disney. Both quotes are shown, with a line that they are not the same metric.
- April 2021 is the end of one Disney role and the start of the next. The day is not on the CV, so it is neither an overlap nor a gap.
- Certifications have no date, no AWS level, and no credential id.
- "Present" is not converted into a number of years.
- A question that contains an instruction to ignore the index is refused in full, including any legitimate half (q24).

Decisions, cuts, AI use, and the two review comments are in [DECISIONS.md](DECISIONS.md).

## AI use and time

Grok, in Cursor, drafted the code and the write-up in this session. The bullets were checked against the CV and left as written. The model did not decide whether Staff Software Engineer is a held title.

No template and no prior project. The CV is the source for the scored example. Everything else was written for this exercise.

Time spent (wall clock, 14 December 2026, local):

| Slice | Clock | Minutes |
| --- | --- | --- |
| Knowledge layer, extractive assistant, eval, first write-up | 15:01–15:24 | ~23 |
| Any-resume + job-description meeting load | 15:39–15:59 | ~20 |
| Local web UI (sources + fallback on the page) | 15:59–16:07 | ~8 |
| Gap check against the brief, docs, commits, local `submission` tag | 16:07–16:12 | ~5 |
| **Total** | | **~56** |

Under the two-hour box. Reading the brief sat just before the first slice and is not included. If a later edit runs past this note, say so rather than leave a stale number.

## Local submission checklist

These items from the brief are done in this working tree. GitHub create/push/email are left to you.

- [x] Root `README.md` with install/run, architecture, eval, limits, AI use, time
- [x] Runnable with one command path; stdlib only (`requirements.txt`); `.env.example`; no committed secrets
- [x] Knowledge sources, eval dataset, eval script, committed results
- [x] Meaningful commit history (not one “initial commit”)
- [x] Declared reuse: none
- [x] Local tag: `git tag submission` (re-point with `git tag -f submission` if you amend after)

Suggested GitHub name when you publish: `bjak-lead-engineer-michael-young`. The git author on this machine was already configured; I did not change it.
