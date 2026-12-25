"""Decide whether a prediction matches CUAD's label. docs/matching_rules.md explains the rules."""

import re
import unicodedata
from datetime import date

from rapidfuzz import fuzz

from contract_pipeline.schema import Duration, Unit

NEARLY_EQUAL = 90  # rapidfuzz ratio, 0-100: forgives typos such as "Massachussets"
QUOTE_OVERLAP = 0.5  # the threshold CUAD's own scoring script uses
LONGEST_CONTAINING_QUOTE = 60  # words

IGNORED_IN_NAMES = set(
    "inc incorporated corp corporation co company llc ltd limited lp llp plc gmbh ag sa spa nv bv "
    "pte pty kg mr mrs ms dr".split()
)
COUNTRY_NAMES = {"peoples republic of china": "china", "prc": "china", "uk": "united kingdom"}


def words(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower().replace("&", " and ")
    text = re.sub(r"[.'\u2019]", "", text)  # L.L.C. -> llc
    return re.sub(r"[^\w]|_", " ", text).split()


def nearly_equal(a: str, b: str) -> bool:
    return bool(a and b) and fuzz.ratio(a, b) >= NEARLY_EQUAL


# ---------------------------------------------------------------- parties


def party_key(name: str) -> str:
    kept = [w for w in words(name) if w not in IGNORED_IN_NAMES]
    return " ".join(kept or words(name))


def label_parties(value: str) -> list[str]:
    """Party names in a label such as 'Acme Inc. ("Company"); Beta LLC ("Buyer")'.

    Drops defined terms, blanks, and entries that only refer back to the parties, such as
    '"Acme and Beta (each a "Party")'.
    """
    names, known = [], set()
    for entry in re.split(r";|\)\s*,", value.replace("\u201c", '"').replace("\u201d", '"')):
        aliases = {party_key(a) for a in re.findall(r'"([^"]+)"', entry)}
        name = re.split(r'\s*\([^()"]*"|"|\s+including (?:its|his|her)\b', entry.strip(" ("))[0]
        key = party_key(name)
        parts = [party_key(p) for p in re.split(r"\band\b", re.split(r"\bshall\b|, a\b", name)[0])]
        refers_back = len(parts) > 1 and all(p in known for p in parts if p)
        if key and not refers_back and not key.startswith("each of"):
            names.append(" ".join(name.split()).strip(" ,"))
        known |= aliases | {key}
    return names


def same_party(gold: str, predicted: str) -> bool:
    a, b = party_key(gold), party_key(predicted)
    if nearly_equal(a, b):
        return True
    # A few labels put several names in one entry: "WYZZ, Inc. and WYZZ Licensee, Inc."
    several = re.split(r"\band\b|/|,(?=\s*M[rs]\b)", gold)
    return len(several) > 1 and any(nearly_equal(party_key(p), b) for p in several)


# ---------------------------------------------------------------- law, renewal term, dates


def law_keys(value: str) -> set[str]:
    """'England; Wales' -> {'england', 'wales'} and 'Ontario, Canada' -> {'ontario'}"""
    keys = set()
    for place in re.split(r";|\band\b|/", value):
        key = " ".join(words(place.split(",")[0]))
        key = re.sub(r"^(the )?(state|commonwealth|province) of ", "", key)
        key = COUNTRY_NAMES.get(key, key)
        keys.add(re.sub(r"^(federal )?republic of ", "", key))
    return keys - {""}


def duration_key(count: float, unit: str) -> tuple[float, str]:
    """12 months equals 1 year, and 1 week equals 7 days. Days and months are never mixed."""
    if unit in (Unit.YEAR, Unit.MONTH):
        return count * (12 if unit == Unit.YEAR else 1), "months"
    return count * (7 if unit == Unit.WEEK else 1), "days"


def label_durations(value: str) -> set[tuple[float, str]]:
    """'2 successive 10 years' -> {(120, 'months')}. The number of renewals is ignored."""
    found = re.findall(r"(\d+(?:\.\d+)?)\)?\s*(day|week|month|year)", value.lower())
    return {duration_key(float(count), unit) for count, unit in found}


def can_score(field: str, label_value: str) -> bool:
    """False for the few labels whose wording gives nothing to compare with."""
    if field == "parties":
        return bool(label_parties(label_value))
    if field == "renewal_term":
        return "perpetual" in label_value.lower() or bool(label_durations(label_value))
    return True


def same_value(field: str, label_value: str, predicted) -> bool:
    """For every field except parties, which holds a list and is scored name by name."""
    if field == "governing_law":
        return any(nearly_equal(a, b) for a in law_keys(label_value) for b in law_keys(predicted))
    if field == "renewal_term":
        if isinstance(predicted, Duration):
            return duration_key(predicted.count, predicted.unit) in label_durations(label_value)
        return predicted in label_value.lower()
    if isinstance(predicted, date):
        return predicted.isoformat() == label_value
    return predicted == label_value


# ---------------------------------------------------------------- quotes


def same_passage(gold: str, predicted: str) -> bool:
    a, b = words(gold), words(predicted)
    if not a or not b:
        return False
    if len(set(a) & set(b)) / len(set(a) | set(b)) >= QUOTE_OVERLAP:
        return True
    # The label for a date is often just "June 21, 1999", while a useful quote is the sentence.
    return len(b) <= LONGEST_CONTAINING_QUOTE and f" {' '.join(a)} " in f" {' '.join(b)} "
