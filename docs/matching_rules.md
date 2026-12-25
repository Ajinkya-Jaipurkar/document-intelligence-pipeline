# How predictions are matched to labels

The code is in `evaluation/matching.py` and `evaluation/metrics.py`. These rules were fixed before
any LLM was run, using the dev labels and contracts outside both splits.

## What is counted

| CUAD label | Prediction | Counted as |
|---|---|---|
| Has a value | Same value | True positive |
| Has a value | Different value | False positive **and** false negative |
| Has a value | Null | False negative |
| Absent | Null | Correct null |
| Absent | Any value | False positive |
| Clause found, but no usable value | Anything | Value not scored, quote still scored |

- **Precision** = TP / (TP + FP). When the system gives a value, how often is it right?
- **Recall** = TP / (TP + FN). Of the values that exist, how many did it get right?
- **F1** = 2TP / (2TP + FP + FN).
- **Correct nulls** = of the contracts where the clause is absent, how many got null.
  A true negative never enters F1, so it is reported on its own.
- **Average** is the plain mean of the 8 F1 scores.
- **95% interval**: contracts are redrawn at random 1,000 times and the score is recomputed.

## When two values are the same

| Field | Rule |
|---|---|
| Parties | Scored name by name. Case, punctuation, titles and suffixes such as Inc. or Ltd. are ignored, then the names must be 90% similar. |
| Dates | The exact same day. "Perpetual" only matches "perpetual". |
| Governing law | The same place, ignoring "State of" and similar. 90% similar is enough, since labels contain typos. If the label lists several places, one is enough. |
| Renewal term | The same length: 12 months equals 1 year. How often it renews is ignored, because CUAD records that inconsistently. |
| Termination for convenience, liability cap | Both say the clause exists. The cap amount is not scored, because CUAD has no label for it. |

## When two quotes are the same

Either is enough:
1. The quotes share at least half their distinct words (Jaccard 0.5, as in CUAD's own script).
2. The predicted quote contains the whole label quote and is at most 60 words long. Labels for
   dates are often just "June 21, 1999", while a useful quote is the sentence around it.

Quotes are not scored for parties, because CUAD labels each name and alias there, not a passage.

## Known weak points
- One accepted place out of several is lenient for governing law.
- Ignoring company suffixes would treat "Acme Inc." and "Acme LLC" as the same party.
- An expiry date that is one day off counts as wrong.
