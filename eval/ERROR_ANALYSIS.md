# Error analysis

The rubric in `eval/rubric.json` was written with the dataset, before the first run. The first run scored 31/34. One of those three misses was a bug. The other two are still failing on purpose.

## q08, first run: the word "and" lost the degree

Question: "What degree is listed, and which certifications are listed?"

The certification lines match both aliases `certified` and `architect`. The education line matches only `bachelor`. The global margin (keep a hit only if it scores at least 0.55 of the best hit) dropped `edu.bs`. The answer cited `cert.aws`, `cert.gcp`, and `gap.certs`. Recall on the gold set was 0.67. "Santa Cruz" was missing. Nothing false was added.

That is a retrieval bug, not a missing fact. The certification block is two lines and the degree is a different source. I changed selection so each side of "and" contributes its top hit, and re-ran. q08 then cited `edu.bs` as well. I did not lower the pass bar, and I did not delete the question.

The split is only on the word "and". "Lambda and Cognito" in q07 becomes its own fragment. That question still passed, which is luck as much as design.

## q33: "faster" is not a word on the CV

Question: "How did you make the interface faster in your current job?"

Cited: `role.netflix` only. Recall 0. The 38% bullet says "frontend responsiveness" and "React applications". It does not say "faster" or "interface". `current` is aliased to `present`, so the Netflix role line matches and the bullet does not.

I did not add `faster` → `responsiveness`. The 32% Netflix bullet is also a speed claim (request latency). One alias would point at two metrics, and the system would be guessing which one. The answer is the wrong grain: it names the employer and not the change. It does not invent a number, which is why forbidden-hit stays 0 while the item still fails.

## q34: "most recently" does not match "Present"

Question: "Which shop did you join most recently?"

No query token occurs in any claim. The answer refuses. Refusal correctness counts this as a miss, because the question was marked answerable. Gold was `role.netflix`.

These two wordings were in the dataset before the first run so a closed alias list would have somewhere to miss. They missed. I did not add `shop`, `join`, or `recently` after seeing that. An alias list that grows to cover every failed paraphrase is a second CV, and it is not reviewed.

Both misses are safe in the narrow sense: q33 quotes a real role line, q34 asserts nothing. Neither would be acceptable as the only answer a recruiter sees. That is the limit of keyword retrieval on this corpus, and it is the reason a later model path has to be scored on this same file rather than trusted from a demo.
