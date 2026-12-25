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

## Known limits of the labels
- Some labels are wrong or missing. One contract states Washington law but has no answer.
- "Cap on Liability" is broad. It includes time limits on claims, and some labelled clauses only
  exclude certain types of damages.
- Only 24 test contracts have a renewal term with a usable value, so that score will be uncertain.
- Every test contract has parties, so correct nulls cannot be measured for that field.
