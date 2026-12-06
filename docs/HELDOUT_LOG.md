# Held-out log

Every run of `docai heldout`, in order. Failed claims are recorded here and are not re-run.

## 2026-12-06, run 1 (seeds 101–105)

Decision files locked in `reports/heldout.lock` before the run. Held-out shocks not seen in development: the
procurement office changes 35% of its forms (labels the rules have never seen), a call-for-proposals deadline
multiplies grant volume by four for three days, the on-prem GPU server is down for a day, and the citizens'
directorate receives mostly German.

**13 of 15 claims hold.** Against clerks keying every document: cost −80%, clerk hours −92%, documents with a
wrong field 0.60% against 1.49%. No restricted document reached the cloud; a router that ignores residency sent
about 15 there on the outage day. None of the 2,369 new-form documents left wrong without a person.

Two claims failed and stay failed:

- **most_finish_without_a_person** (≥ 85%): 77.7%. New forms cannot pass the edge gate (the rules cannot read
  their date) and the agreement check cannot corroborate a model's date without the rules, so every new-form
  document goes to a clerk. That is the intended behaviour, slower rather than silently wrong, but the claim did
  not allow for it. Clerk hours rose from about 70 to 158 a quarter.
- **deadlines** (at most a fifth of today's misses): 3.5% against 16.0%, a ratio of 0.22. The extra reviews from
  new forms and the grants burst queue at the clerks.

What else is weaker than development:

- Wrong documents rose from 0.41% to 0.60%, with an interval against clerks of −80% to −39%.
- Rules got every field right on 41% of phone photos and 0% of new forms; both go to a model and then usually to a
  clerk.
- The on-prem server still does not pay: €366 per 1,000 documents without it against €777 with it.

The fix for new forms is operational: add the new labels to the rules once confirmed (SKILLS.md) and re-set the
gate on fresh documents. That would be a new held-out split, not a re-run of this one.
