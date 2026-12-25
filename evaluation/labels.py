"""Load CUAD's expert labels for our 8 fields.

Values come from master_clauses.csv (normalized answers). Quotes come from CUAD_v1.json,
because its spans are copied exactly from the contract text.
"""

import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from evaluation.download import CUAD

# our field name -> (column in the CSV, category name in the JSON)
FIELDS = {
    "parties": ("Parties", "Parties"),
    "agreement_date": ("Agreement Date", "Agreement Date"),
    "effective_date": ("Effective Date", "Effective Date"),
    "expiration_date": ("Expiration Date", "Expiration Date"),
    "governing_law": ("Governing Law", "Governing Law"),
    "renewal_term": ("Renewal Term", "Renewal Term"),
    "termination_for_convenience": ("Termination For Convenience", "Termination For Convenience"),
    "liability_cap": ("Cap On Liability", "Cap On Liability"),
}
DATE_FIELDS = {"agreement_date", "effective_date", "expiration_date"}
YES_NO_FIELDS = {"termination_for_convenience", "liability_cap"}

# present:    the contract has the clause and the label gives a usable value
# unresolved: the clause is there, but the label has no complete value (redacted, or it
#             depends on an unknown date). Score the quote only.
# absent:     no clause. The correct output is null.
Status = Literal["present", "unresolved", "absent"]


@dataclass(frozen=True)
class Label:
    status: Status
    value: str | None  # dates are ISO; everything else is CUAD's own wording
    quotes: tuple[str, ...]


@dataclass(frozen=True)
class Contract:
    id: str  # title in CUAD_v1.json, which is also the TXT file name
    contract_type: str
    pdf: Path  # relative to the CUAD folder
    text: str
    labels: dict[str, Label]


def parse_cuad_date(answer: str) -> date | None:
    """Parse CUAD's m/d/yy or m/d/yyyy. Returns None if any part is missing or redacted."""
    for pattern in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(answer.strip(), pattern).date()
        except ValueError:
            continue
    return None


def make_label(field: str, answer: str, quotes: tuple[str, ...]) -> Label:
    answer = answer.strip()
    if field in YES_NO_FIELDS:
        if answer.lower() == "yes":
            return Label("present", "yes", quotes)
        return Label("absent", None, quotes)
    if not answer:
        return Label("unresolved" if quotes else "absent", None, quotes)
    if field in DATE_FIELDS:
        if field == "expiration_date" and answer.lower() == "perpetual":
            return Label("present", "perpetual", quotes)
        parsed = parse_cuad_date(answer)
        if parsed is None:
            return Label("unresolved", None, quotes)
        return Label("present", parsed.isoformat(), quotes)
    if "[]" in answer.replace(" ", ""):
        return Label("unresolved", None, quotes)
    return Label("present", answer, quotes)


def file_key(name: str) -> str:
    """Match names across CUAD's files, which differ in case, punctuation and suffix."""
    name = re.sub(r"\.pdf\W*$", "", name.strip(), flags=re.IGNORECASE)
    name = unicodedata.normalize("NFKD", name)  # so É matches both ways of encoding it
    return re.sub(r"[^a-z0-9]", "", name.lower())


def match_pdf(key: str, pdfs: dict[str, Path]) -> Path:
    """Find a contract's PDF, allowing for file names that were cut short or extended."""
    if key in pdfs:
        return pdfs[key]
    close = [path for k, path in pdfs.items() if k.startswith(key) or key.startswith(k)]
    if len(close) != 1:
        raise ValueError(f"No unique PDF for {key}: {close}")
    return close[0]


TYPE_NAMES = {
    "Affiliate Agreement": "Affiliate",
    "Affiliate Agreements": "Affiliate",
    "Endorsement Agreement": "Endorsement",
    "Joint Venture _ Filing": "Joint Venture",
}


def contract_type(pdf: Path) -> str:
    folder = pdf.parent.name
    folder = TYPE_NAMES.get(folder.replace("Affiliate_", "Affiliate "), folder)
    return re.sub(r" Agreements?$", "", folder.replace("_", " "))


def load_contracts(cuad: Path = CUAD) -> list[Contract]:
    with (cuad / "master_clauses.csv").open(encoding="utf-8", newline="") as f:
        rows = {file_key(row["Filename"]): row for row in csv.DictReader(f)}
    documents = json.loads((cuad / "CUAD_v1.json").read_text(encoding="utf-8"))["data"]
    pdfs = {
        file_key(p.name): p.relative_to(cuad)
        for p in (cuad / "full_contract_pdf").rglob("*")
        if p.suffix.lower() == ".pdf"
    }

    contracts = []
    for document in documents:
        title = document["title"]
        paragraph = document["paragraphs"][0]
        spans = {
            qa["id"].rsplit("__", 1)[1]: tuple(a["text"] for a in qa["answers"])
            for qa in paragraph["qas"]
        }
        row = rows[file_key(title)]
        pdf = match_pdf(file_key(title), pdfs)
        labels = {
            field: make_label(field, row[f"{column}-Answer"], spans[category])
            for field, (column, category) in FIELDS.items()
        }
        contracts.append(Contract(title, contract_type(pdf), pdf, paragraph["context"], labels))
    return sorted(contracts, key=lambda c: c.id)
