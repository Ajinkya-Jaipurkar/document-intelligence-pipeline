# Results

Every number comes from a stored run. The rules for a match are in
[matching_rules.md](matching_rules.md), and the mistakes are in [error_analysis.md](error_analysis.md).

## Test split: 100 contracts, run once

Model `gemini-3.5-flash-lite`, prompt v2, frozen at commit `ad28162` before the run (`a3961ead`).

| | Regex baseline | LLM pipeline |
|---|---|---|
| Average F1 (95% interval) | 53% (48% to 57%) | **88%** (85% to 91%) |
| Correct nulls | 202 of 230 | 212 of 230 |
| Median seconds per contract | under 0.1 | 4.5 (slowest 5%: over 10.3) |
| Cost per contract | none | $0.0091 at paid prices |

| Field | Precision | Recall | F1 | F1, 95% interval | Correct nulls | Quote F1 |
|---|---|---|---|---|---|---|
| parties | 90% | 85% | 87% | 79% to 94% | n/a | n/a |
| agreement_date | 92% | 88% | 90% | 83% to 95% | 6 of 7 | 67% |
| effective_date | 92% | 82% | 87% | 80% to 92% | 13 of 17 | 67% |
| expiration_date | 88% | 77% | 82% | 72% to 90% | 17 of 20 | 88% |
| governing_law | 96% | 93% | 95% | 90% to 98% | 11 of 11 | 93% |
| renewal_term | 100% | 88% | 93% | 84% to 100% | 69 of 69 | 79% |
| termination_for_convenience | 83% | 78% | 81% | 70% to 89% | 57 of 63 | 69% |
| liability_cap | 93% | 88% | 90% | 84% to 96% | 39 of 43 | 53% |
| **Average** | | | **88%** | 85% to 91% | | |

26 contracts needed a second or third attempt. In 3, a check still failed after three attempts, so
that value was returned as null.

The regex time includes PDF parsing. The LLM time is model time only, summed over all attempts.
Prices are Google's paid prices on 25 December 2026. The run itself used a free-tier key.

## Choosing the prompt: 50 dev contracts

Same model and same code, only the prompt differs (runs `111a5900` and `215e44cb`).

| | Prompt v1 | Prompt v2 |
|---|---|---|
| parties F1 | 77% | 86% |
| agreement_date F1 | 98% | 97% |
| effective_date F1 | 86% | 91% |
| expiration_date F1 | 92% | 92% |
| governing_law F1 | 98% | 99% |
| renewal_term F1 | 97% | 97% |
| termination_for_convenience F1 | 86% | 94% |
| liability_cap F1 | 89% | 94% |
| **Average F1** | 90.4% | **93.7%** |
| Correct nulls | 92 of 113 | 106 of 113 |
| Average quote F1 | 73% | 74% |
| Cost per contract, paid price | $0.0076 | $0.0070 |
| Median seconds | 3.3 | 2.7 |
| Contracts retried | 9 | 4 |

The gain in average F1 is 3.3 points, with a 95% interval from -0.6 to +7.7. So v2 is probably
better, but 50 contracts do not prove it. v2 was chosen because it was also better on correct nulls,
cost and speed.

## How to read these numbers

- **Dev is higher than test** (94% against 88%). Prompt v2 was written by reading dev mistakes, so
  its dev score is flattering. The test score is the one to quote.
- **Only one model was compared.** `gemini-3.8-flash` was tried twice, but Google's service was
  overloaded: one attempt ended with error 503, and the other needed 3 minutes for its first contract.
- **Answers vary between runs.** Prompt v1 was run twice on dev, with two extra checks in the code
  the second time. The averages differed by 0.4 points, but parties F1 went from 85% to 77%.
