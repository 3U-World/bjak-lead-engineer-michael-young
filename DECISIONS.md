# Decisions

## What I decided

1. **Quote the claims. Do the model work only as an optional phrasing step.** I considered embeddings over the bullets, and I considered sending the whole CV to a model with no checker. The corpus is 70 claims. A nearest neighbour can attach a Disney bullet to a Netflix question and still look fluent. A missed keyword fails in `eval/results.md`, where it can be seen. The committed score is the extractive path. `ASSISTANT_MODE=llm` calls an OpenAI-compatible API and is kept only if every citation id was in the retrieved set; otherwise the user sees the quotes. That check was not what the eval ran.

2. **Attach conflict notes by a trigger, not by search.** I considered putting the curator notes in the same BM25 index as the jobs. The fintech note names Netflix, Disney, and Zoic, so it would have shown up on ordinary questions about those employers. Notes are cited only when `assistant/notes.py` matches. A note with no trigger fails `test_every_curator_note_has_a_trigger`.

3. **Score with strings and citation ids. No model judge.** I considered a second model grading groundedness. On this path the answer is a list of quotes, so the judge would mostly be grading itself. A pass is: every `must_contain` string is present, no `must_not` string is present, a refusal cites nothing, and every gold id is cited. The numerator and denominator are in `eval/rubric.json`. Anyone can recompute them with `python -m eval.run`.

4. **Leave the Staff title unresolved.** The header line is `Senior Software Engineer | Staff Software Engineer`. No role uses Staff. The PDF filename, and a job-description `.docx` that I did not index, both use "Staff Software Engineer". I considered treating the header as a target title and deleting it. The CV does not say that. `conflict.title` is cited on a staff/titles question, and the answer says it will not pick a side.

5. **Drop email, phone, and ZIP. Keep the city and the LinkedIn URL.** I considered committing the PDF unchanged. The questions do not need the phone number, and this repo is meant to be read. The LinkedIn URL is printed on the CV, so it stays. The profile was not fetched.

6. **Treat a job description as a separate kind, never as experience.** After the core slice, I needed any resume + posting for a meeting. I considered merging the posting into the same BM25 corpus. That would let "Kubernetes" on a job ad answer "what have you built?" I store job lines as kind `job`, retrieve them only for posting or fit questions, and label them on the page and in the CLI.

7. **Ship a local page that shows sources, not a chat product.** The brief accepted a CLI if sources were visible. I kept the CLI and added `python -m assistant.web` so a reviewer can see the same sources and the same refusal without reading the terminal. There is no conversation memory and no model streaming. The audience is the person reviewing the exercise.

## What I cut

A vector store, a LinkedIn fetch, conversation memory, and a measured LLM eval run. Inside the time box the thing that can be wrong in public is a fabricated employer, so the scored slice is the claim index, the refusal rules, and the question file. The meeting loader and the local page came after that slice and do not change the extractive score.

Next:

1. Run `python -m eval.run --mode llm` with a real key and record citation-check fallback rate. Keep a model only if forbidden hits stay at 0 and the fallback rate is under 10% on this dataset.
2. Add a LinkedIn export as a second human source and re-score the Staff title. If the profile agrees with the roles, the header stays a conflict until the CV is edited.
3. Replace the `"and"` split with something that is tested on conjunctions that are not clause boundaries. q07 contains "Lambda and Cognito" and only passed anyway.

## AI use

Grok, in Cursor, drafted the loader, the retriever, the eval harness, the meeting ingest, the local page, and these notes, in this session. I checked the bullets against the CV PDF and left the wording. I removed email, phone, and ZIP. I excluded the job-description document from the knowledge base. After the first eval run I added the per-clause top hit because q08 had dropped the degree. I did not add aliases to make q33 or q34 pass.

The model was not allowed to decide whether Staff Software Engineer is a job that was held. That stays a conflict.

No starter template and no prior project. The CV text is the source for the scored example. The code and the notes were written for this exercise.

## Self-review

If this arrived as someone else's pull request I would ask for two changes before calling the model path safe:

1. Reject a model reply that contains a sentence with no citation. The current check only requires that some id is present and that every id was retrieved. "I led the payments platform. [role.netflix]" would pass, and the quotes would then be replaced by that reply.
2. The `"and"` splitter will cut "Lambda and Cognito" into its own piece, and it will miss "as well as". I would want two dataset questions that exist only to pin that behaviour down, plus a failure when a new curator note has no trigger. The trigger test already exists. The conjunction test does not.
