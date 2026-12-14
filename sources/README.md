# Knowledge layer

The assistant answers from these files and from nowhere else.

## What it can see

One CV, split by section so a citation names the section. Claim text is the paragraph under each `<!-- claim: ... -->` marker.

| File | What it is |
| --- | --- |
| `cv-header.md` | Name, header title line, city, LinkedIn URL |
| `cv-summary.md` | Summary sentences, verbatim |
| `cv-skills.md` | Skill lines, verbatim |
| `cv-experience.md` | Four roles and their bullets |
| `cv-education.md` | One degree |
| `cv-certifications.md` | Two certification lines |
| `curator-notes.md` | Conflicts and gaps. Not written by the candidate |

The CV was a PDF: `Michael_Young_Doit_Staff_Software_Engineer_1.pdf`. A `.docx` in the same folder is a job description for a Staff Software Engineer role at a company that is not one of the employers. That file is not indexed. Putting it in the corpus would let the assistant recite a job spec as if it were experience.

LinkedIn was not fetched. The URL is stored because it is printed on the CV. The profile text is not.

## Cleaning

- Email, phone, and ZIP were dropped before commit. The city (Irvine, CA) stayed. Those contact fields are not needed to answer interview questions, and this repository is meant to be read by other people.
- Wrapped PDF lines were joined with spaces. Wording of bullets, summary, skills, and certification lines was not rewritten.
- Each role heading joins the title line and the employer line. Disney and Zoic headings had no city on the CV, so none was added. The Netflix ZIP was removed rather than copied.
- Education is the degree, school, and year range joined with commas. All three fragments are from that entry.
- No metric, employer, title, or date was added. Grammar in the CV was left as written, including "tradeoffs" in one Netflix bullet and "trade-offs" in another.

## How it is stored and retrieved

There is no vector index. `assistant/load.py` reads every `sources/*.md` claim marker into memory. That is the index.

Retrieval is BM25 over claims whose kind is `fact` or `role` (`assistant/retrieve.py`). A bullet's search text is the employer string from its claim marker plus the bullet. The employer is copied from the role heading; it is not a new fact, and it is not part of the quoted bullet. The text shown for a bullet is only the bullet. If a bullet is used, its parent role is cited too, so the title and dates stay attached. Stuffing the whole role heading into every bullet would mark every Netflix bullet as "Present".

Conflict and gap notes are not in the BM25 corpus. They are attached by the trigger table in `assistant/notes.py`. A fintech warning that mentions every employer would otherwise ride along on ordinary Zoic questions.

A closed alias list maps a few recruiter words onto CV words (`current` → `present`, `degree` → `bachelor`). It is not a general thesaurus. A question with "and" also keeps the top hit of each side, after the first eval run showed the global score margin dropping the degree when the question also asked for certifications.

## Adding a source later

1. Add `sources/<name>.md` with the same claim markers.
2. Use a new `source` file and, for a new employer, the exact employer string on each claim.
3. If the new source creates a conflict or a gap, add a note in `curator-notes.md` and a trigger in `assistant/notes.py`. The test `test_every_note_has_a_trigger` fails if a note has no trigger.
4. Run `python -m unittest -q` and `python -m eval.run`.

No schema change and no reindex step. The marker format is the schema.

## The conflict the questions land on

The header title line is `Senior Software Engineer | Staff Software Engineer`. No role uses Staff Software Engineer. The roles are Senior Software Engineer at Netflix (Nov 2021–Present), Senior Software Engineer at Walt Disney Animation Studios (Apr 2021–Oct 2021), Software Engineer at Walt Disney Animation Studios (Jun 2018–Apr 2021), and Software Engineer at Zoic Studios (Sep 2016–May 2018).

When a question matches the title trigger (`staff` or `titles`), the answer includes `hdr.title` if retrieval finds it and always includes `conflict.title`. The opening line says the sources disagree and the answer will not pick a side. The header is not rewritten into "Staff Software Engineer at Netflix".

A second, related disagreement: the summary says "fintech and fraud detection", and none of the employers is a bank or a financial-services firm. Fraud-detection work is described only under Netflix. A question that says fintech, bank, or financial-services gets `conflict.fintech` plus whatever the summary and Netflix bullets support. The assistant does not invent a fintech employer.

## Other gaps, and what a question gets

- **35% appears twice.** Netflix: deployment failures. Disney Software Engineer: processing throughput. If both claims are in the answer, it says those percentages are different metrics and are not combined.
- **April 2021** is the end month of one Disney role and the start month of the next. The day is not on the CV. The note says it is not recorded as an overlap and not recorded as a gap.
- **Certifications** have no date, no AWS level, and no credential id. A certification question cites the line and `gap.certs`. It does not invent a year.
- **Google Cloud** appears as a certification only. No role mentions GCP. A GCP question cites that gap. "Did you work at Google?" is an employment question and is refused, because Google is not an employer on the CV.
- **Present** has no as-of date. Questions that ask how many years or how long get `gap.asof`. Date ranges are not converted into a count.
- **Education** is 2011–2016 with no month. Zoic starts Sep 2016. The CV does not say the degree was finished first.
- **No product or system is named.** A "what product" question gets `gap.products` and does not invent one.
- **Netflix and the contact line** both say Irvine, CA. The CV does not name an office or say on-site versus remote.
- **LinkedIn** URL only.

## What was redacted, and what was not added

Redacted: email, phone, ZIP. Reason: not needed for the questions, and the repo is shared.

Not added: the job-description document, LinkedIn profile text, office sites, graduation day, certification dates, a tenure calculation, product names, or a resolution of the Staff title.
