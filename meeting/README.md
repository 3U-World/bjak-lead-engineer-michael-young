# This meeting

Put the files for the next meeting here. They are not committed.

- `resume.pdf`, `resume.docx`, `resume.md`, or `resume.txt`
- `job.pdf`, `job.docx`, `job.md`, or `job.txt` (optional)

Then ask from the repo root:

```text
python -m assistant "What is your current role?"
python -m assistant "What does the job description require?"
python -m assistant "Do I meet the requirements?"
```

Or pass paths, which overrides this folder:

```text
python -m assistant --resume path\to\resume.docx --job path\to\job.txt "Where do you work now?"
```

The resume is the only source for what the candidate has done. The job description is quoted only when the question is about the posting or about fit, and those lines are labeled "Job description". If this folder is empty, the assistant uses the worked example in `sources/`.
