"""Precision, recall, F1 and correct nulls per field, with confidence intervals."""

import random
from dataclasses import dataclass

from contract_pipeline.schema import ContractData, FieldResult
from evaluation.labels import FIELDS, Label
from evaluation.matching import can_score, label_parties, same_party, same_passage, same_value


@dataclass(frozen=True)
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)

    @property
    def precision(self) -> float | None:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else None

    @property
    def recall(self) -> float | None:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else None

    @property
    def f1(self) -> float | None:
        total = 2 * self.tp + self.fp + self.fn
        return 2 * self.tp / total if total else None


@dataclass(frozen=True)
class Score:
    """One field in one contract. None means there was nothing to score."""

    value: Counts | None
    quote: Counts | None
    null_correct: bool | None  # only when the label says the clause is absent


def count_matches(gold: list[str], predicted: list[str], same) -> Counts:
    """The counting in CUAD's own script: every label is found or missed, and every prediction
    that matches no label is a false positive."""
    found = sum(any(same(g, p) for p in predicted) for g in gold)
    wrong = sum(not any(same(g, p) for g in gold) for p in predicted)
    return Counts(tp=found, fp=wrong, fn=len(gold) - found)


def score_field(field: str, label: Label, result: FieldResult) -> Score:
    quote = None
    # Skipped for parties: CUAD labels each name and alias there, not a passage.
    # Skipped when the label has a value but no quote: there is nothing to compare with.
    if field != "parties" and (label.quotes or label.status == "absent"):
        quote = count_matches(list(label.quotes), result.quotes, same_passage)

    predicted = result.value
    if label.status == "absent":
        wrong = len(predicted) if isinstance(predicted, list) else int(predicted is not None)
        return Score(Counts(fp=wrong), quote, predicted is None)
    if label.status == "unresolved" or not can_score(field, label.value):
        return Score(None, quote, None)
    if field == "parties":
        return Score(
            count_matches(label_parties(label.value), predicted or [], same_party), quote, None
        )
    if predicted is None:
        return Score(Counts(fn=1), quote, None)
    if same_value(field, label.value, predicted):
        return Score(Counts(tp=1), quote, None)
    return Score(Counts(fp=1, fn=1), quote, None)  # a wrong value is both


Scores = dict[str, Score]  # one contract: field name -> score


def score_contract(labels: dict[str, Label], data: ContractData) -> Scores:
    return {field: score_field(field, labels[field], getattr(data, field)) for field in FIELDS}


def total(scores: list[Scores], field: str, part: str) -> Counts:
    counts = (getattr(contract[field], part) for contract in scores)
    return sum((c for c in counts if c is not None), Counts())


def macro_f1(scores: list[Scores]) -> float:
    """The plain average over fields, so a field with many labels does not dominate."""
    values = [total(scores, field, "value").f1 for field in FIELDS]
    values = [v for v in values if v is not None]
    return sum(values) / len(values)


def interval(scores: list[Scores], metric, samples: int = 1000, seed: int = 0):
    """95% bootstrap interval: recompute the metric on contracts drawn again at random."""
    rng = random.Random(seed)
    results = (metric(rng.choices(scores, k=len(scores))) for _ in range(samples))
    ordered = sorted(r for r in results if r is not None)
    if not ordered:
        return None, None
    return ordered[int(0.025 * len(ordered))], ordered[int(0.975 * len(ordered)) - 1]


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def metrics_table(scores: list[Scores]) -> str:
    lines = [
        "| Field | Precision | Recall | F1 | F1, 95% interval | Correct nulls | Quote F1 |",
        "|---|---|---|---|---|---|---|",
    ]
    for field in FIELDS:
        value = total(scores, field, "value")
        low, high = interval(scores, lambda s, f=field: total(s, f, "value").f1)
        nulls = [s[field].null_correct for s in scores if s[field].null_correct is not None]
        lines.append(
            f"| {field} | {percent(value.precision)} | {percent(value.recall)} "
            f"| {percent(value.f1)} | {percent(low)} to {percent(high)} "
            f"| {f'{sum(nulls)} of {len(nulls)}' if nulls else 'n/a'} "
            f"| {percent(total(scores, field, 'quote').f1)} |"
        )
    low, high = interval(scores, macro_f1)
    lines.append(
        f"| **Average** | | | **{percent(macro_f1(scores))}** "
        f"| {percent(low)} to {percent(high)} | | |"
    )
    return "\n".join(lines)
