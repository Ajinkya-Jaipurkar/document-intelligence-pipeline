# Decisions

## 1. Develop in WSL 2
Windows Smart App Control blocked PyTorch's unsigned DLL. Linux avoids the problem without turning
that protection off, and it matches the Docker container. Cost: extra memory use and about 6 GB of disk.

## 2. Take CUAD from Zenodo
Zenodo publishes a checksum, a DOI and a fixed version, and needs no login. The Hugging Face copy
listed only 200 of the 510 text files when checked in December 2026.

## 3. Three label statuses, not two
CUAD often has a clause but no complete value: 109 of 510 expiration dates, for example, are
redacted or depend on an unknown date. Calling those "absent" would punish a model for finding a
real clause. They are marked "unresolved", and only the quote is scored.

## 4. Our own dev and test split, not CUAD's
CUAD's published split is random by contract. We found 43 groups of related contracts, covering
107 of the 510 (same filing company, or at least half the text in common), so a random split can
put near-copies on both sides. We allow one contract per group, spread across contract types.
Cost: results are not directly comparable with the CUAD paper, which also used a different metric.

## 5. pypdfium2 as the default parser, not Docling
On all 50 dev contracts, pypdfium2 kept 226 of 226 labelled passages and took 0.013 seconds per
page. Docling kept 223 exactly, took 0.105 seconds per page on the GPU, and needs PyTorch.
- Docling lost one liability clause. It mistook ordinary text for a table and dropped the words
  that did not fit its grid. Turning table detection off recovered that clause.
- In some contracts Docling added list numbers that are not in the PDF ("2. (a)"), which is a risk
  when every quote must match the source.
- Docling does produce cleaner paragraphs, headings and tables. Our 8 fields do not need them.

Limits of this test: CUAD's own text was converted from these PDFs, which favours parsers that
read the stored text directly. None of the 50 dev PDFs is a scan, so this says nothing about OCR.
Scanned PDFs are rejected with a clear error.

## 6. The LLM reports, our code decides
The LLM returns what the contract says, such as "5 years, from the effective date". Code then does
the date arithmetic, cleans names and checks every quote. This keeps those steps testable and free
of LLM mistakes. Dates like 5/8/2014 are refused, because the day and month are ambiguous.

## 7. No quote, no value
A value stays only if at least one of its quotes is found in the contract. Otherwise it becomes
null and is reported as a problem, so the extraction step can ask the LLM to try again. A result
with quotes but no value means "the clause is there, but its value is blank, redacted or unclear".

## 8. How a quote is matched to the source
Case, spacing, line breaks and most punctuation are ignored, because PDF parsing changes them.
Everything else must match in order: a dropped "not", a changed number or two stitched passages
fail. Fuzzy matching was rejected because it would accept a missing "not".
On the dev contracts this found 504 of 508 label quotes. In a check with 226 long quotes from
other contracts, it found none. Limit: it proves the quote exists, not that it supports the value.

## 9. The scorer came before the LLM
The matching rules were written, tested by hand-worked examples and committed before any LLM ran,
so they cannot be bent to flatter its results. A regex baseline ran through the same scorer first.
It averages 51% F1 on dev (docs/baseline_dev.md), which is the score an LLM has to beat.

## 10. Score the quote as well as the value
On dev, the regex baseline has 100% precision for "has a liability cap", but its quote F1 is only
18%: it often gives the right answer while pointing at the wrong clause. The value alone hides that.

## 11. A small, locked-down Docker image
- `.dockerignore` blocks everything and allows only four paths, so `.env` and the dataset cannot be
  copied in by accident.
- Two build steps: uv and build files stay in the first, and only the installed packages move on.
- The base image is pinned by digest and packages by `uv.lock`, so a rebuild gives the same versions.
- It runs as a normal user, not root, and contains no PyTorch or Docling. Size: 455 MB on disk,
  of which 198 MB is the Python base image.
- Docker Engine runs inside WSL 2, so Docker Desktop is not needed.

The regex baseline gives identical scores inside and outside the container.

## 12. Retries that say what was wrong
If an answer has the wrong format or an unsupported quote, the LLM gets its answer back with the
failed checks, at most three attempts in total. The answer with the fewest problems is kept, and a
value that still fails is null. Rate limits, server errors and timeouts are retried separately, and
their waiting time is not counted as model latency.

Known weakness: on a dev contract with 19 parties, the LLM named them all but gave no quote. After
two rejections it added a real sentence that names no party, and the check passed. The quote check
proves that a sentence exists, not that it supports the answer. For parties, a quote must now name
at least one of them. Other fields still have this gap.

## 13. Plain Python instead of an LLM framework
A provider is one class with one method. The loop, prompt and storage are ordinary functions, so
each can be tested with a fake LLM. Prompts are numbered files, and each run records its prompt,
model and code version.

## 14. DuckDB for results, Phoenix for debugging
DuckDB is one local file holding every raw answer, so a run can be scored again without calling the
LLM. Phoenix shows the prompts and attempts for one contract. It is optional, runs locally, and the
pipeline works without it.

## 15. Gemini's free tier, for public contracts only
Google may use free-tier content to improve its products. CUAD is public, so that is acceptable
here. Confidential contracts would need a paid tier or a local model.

## 16. The test split was scored once
The prompt, code and matching rules were committed before the test run. Mistakes found on test are
reported in docs/error_analysis.md, not fixed. Fixing them and scoring again would turn test into a
second dev split.

## 17. Compare setups on the same contracts
The interval for the difference between two prompts redraws the same contracts for both. A hard
contract then affects both sides equally. The gain of prompt v2 (+3.3 points, -0.6 to +7.7) is
reported with that doubt, not as proven.

## 18. The API does the work inside the request
An upload waits for its answer, usually a few seconds. That is simple and enough for one user. With
many users or long contracts, uploads would go into a queue and the client would ask for the result.
Bad files are refused before the LLM is called: not a PDF, over 20 MB, damaged, no text, or over
1,000,000 characters. Errors from the LLM service go to our log, not to the caller.

## 19. The service is closed by default
The API has no login, so its port is open to this computer only. Its container cannot write outside
its data volume, and the key is passed in at start. Before real use it would need a login, HTTPS, a
limit on requests per user and a rule for deleting old data.

Phoenix asks for a login when it runs in a container. That stays on, because the traces hold full
contract text. `scripts/phoenix_env.sh` creates random keys for it.

## 20. Tracing only our own steps
FastAPI can send its own traces, including one for every health check. They hid the useful ones, so
Phoenix receives only the contract and its LLM attempts.

## Known limits of the labels
- Some labels are wrong or missing. One contract states Washington law but has no answer.
- "Cap on Liability" is broad. It includes time limits on claims, and some labelled clauses only
  exclude certain types of damages.
- Only 24 test contracts have a renewal term with a usable value, so that score will be uncertain.
- Every test contract has parties, so correct nulls cannot be measured for that field.
