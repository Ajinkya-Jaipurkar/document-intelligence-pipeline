"""Every expected number here was worked out by hand."""

from datetime import date

import pytest

from contract_pipeline.schema import ContractData, FieldResult
from evaluation.labels import FIELDS, Label
from evaluation.metrics import (
    Counts,
    interval,
    macro_f1,
    metrics_table,
    score_contract,
    score_field,
    total,
)

ABSENT = Label("absent", None, ())
LAW = Label("present", "Nevada", ("governed by the laws of Nevada",))
QUOTE = ["governed by the laws of Nevada"]


def law(value, quotes=QUOTE):
    return FieldResult[str](value=value, quotes=quotes)


def test_right_wrong_and_missing_values():
    assert score_field("governing_law", LAW, law("Nevada")).value == Counts(tp=1)
    assert score_field("governing_law", LAW, law("Ohio")).value == Counts(fp=1, fn=1)
    assert score_field("governing_law", LAW, law(None)).value == Counts(fn=1)


def test_absent_label():
    right = score_field("governing_law", ABSENT, law(None, []))
    assert (right.value, right.quote, right.null_correct) == (Counts(), Counts(), True)
    wrong = score_field("governing_law", ABSENT, law("Ohio"))
    assert (wrong.value, wrong.quote, wrong.null_correct) == (Counts(fp=1), Counts(fp=1), False)


def test_unresolved_label_scores_only_the_quote():
    label = Label("unresolved", None, ("governed by the laws of [***]",))
    score = score_field("governing_law", label, law("Nevada"))
    assert (score.value, score.quote, score.null_correct) == (None, Counts(tp=1), None)


def test_parties_are_scored_name_by_name():
    label = Label("present", 'Acme Inc. ("A"); Beta LLC ("B"); Gamma AG', ("Acme",))
    result = FieldResult[list[str]](value=["ACME", "Beta", "Delta"], quotes=["Acme"])
    assert score_field("parties", label, result).value == Counts(tp=2, fp=1, fn=1)


def test_precision_recall_and_f1():
    counts = Counts(tp=6, fp=2, fn=4)
    assert counts.precision == 0.75
    assert counts.recall == 0.6
    assert counts.f1 == pytest.approx(2 / 3)
    assert (Counts().precision, Counts().recall, Counts().f1) == (None, None, None)


def test_totals_over_contracts():
    """Four contracts: right, wrong value, missed, and a value where there is none."""
    results = [(LAW, law("Nevada")), (LAW, law("Ohio")), (LAW, law(None)), (ABSENT, law("Ohio"))]
    scores = [{"governing_law": score_field("governing_law", *r)} for r in results]
    counts = total(scores, "governing_law", "value")
    assert counts == Counts(tp=1, fp=2, fn=2)
    assert counts.f1 == pytest.approx(1 / 3)


def labels_for(field, label):
    return {f: label if f == field else ABSENT for f in FIELDS}


def test_always_answering_null_scores_zero_f1_but_perfect_nulls():
    scores = [
        score_contract(labels_for("governing_law", LAW), ContractData()),
        score_contract(labels_for("governing_law", ABSENT), ContractData()),
    ]
    assert total(scores, "governing_law", "value").f1 == 0
    assert scores[1]["governing_law"].null_correct is True


def test_macro_f1_skips_fields_with_nothing_to_score():
    data = ContractData(governing_law=law("Nevada"))
    scores = [score_contract(labels_for("governing_law", LAW), data)]
    assert macro_f1(scores) == 1


def test_interval_is_repeatable_and_contains_the_score():
    right = {"governing_law": score_field("governing_law", LAW, law("Nevada"))}
    wrong = {"governing_law": score_field("governing_law", LAW, law("Ohio"))}
    scores = [right] * 15 + [wrong] * 5

    def f1(sample):
        return total(sample, "governing_law", "value").f1

    low, high = interval(scores, f1)
    assert low < f1(scores) == 0.75 < high
    assert interval(scores, f1) == (low, high)


def test_table_has_a_row_for_every_field():
    label = Label("present", "2014-05-08", ("May 8, 2014",))
    data = ContractData(
        agreement_date=FieldResult[date](value=date(2014, 5, 8), quotes=["May 8, 2014"])
    )
    table = metrics_table([score_contract(labels_for("agreement_date", label), data)])
    assert "| agreement_date | 100% | 100% | 100% |" in table
    assert all(f"| {field} |" in table for field in FIELDS)
