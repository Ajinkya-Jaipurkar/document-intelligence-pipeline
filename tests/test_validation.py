from datetime import date

import pytest
from pydantic import ValidationError

from contract_pipeline.grounding import SourceText
from contract_pipeline.schema import Extraction, FieldResult
from contract_pipeline.validation import validate

TEXT = """This Agreement is made on May 8, 2014 between Acme, Inc. ("Company") and Beta LLC.
It continues for five years from the date of this Agreement and renews for one year at a time.
It is governed by the laws of the State of Nevada. Liability shall not exceed $1,000."""
MADE_ON = "made on May 8, 2014"
TERM = "continues for five years from the date of this Agreement"

EMPTY = {
    "parties": {"names": [], "quotes": []},
    "agreement_date": {"date": None, "quotes": []},
    "effective_date": {"date": None, "quotes": []},
    "expiration_date": {
        "date": None,
        "term": None,
        "term_starts": None,
        "perpetual": False,
        "quotes": [],
    },
    "governing_law": {"value": None, "quotes": []},
    "renewal_term": {"term": None, "perpetual": False, "quotes": []},
    "termination_for_convenience": {"present": False, "quotes": []},
    "liability_cap": {"present": False, "amount": None, "quotes": []},
}


def run(**answers):
    raw = {field: {**EMPTY[field], **answers.get(field, {})} for field in EMPTY}
    return validate(Extraction.model_validate(raw), SourceText(TEXT))


def test_nothing_found_gives_nulls_and_no_problems():
    data, problems = run()
    assert problems == []
    assert all(result["value"] is None for result in data.model_dump().values())


def test_a_full_answer():
    data, problems = run(
        parties={"names": ['Acme, Inc. ("Company")', "Beta LLC"], "quotes": ["Acme, Inc."]},
        agreement_date={"date": "2014-05-08", "quotes": [MADE_ON]},
        expiration_date={
            "term": {"count": 5, "unit": "year"},
            "term_starts": "agreement_date",
            "quotes": [TERM],
        },
        governing_law={"value": "State of Nevada", "quotes": ["laws of the State of Nevada"]},
        renewal_term={
            "term": {"count": 1, "unit": "year"},
            "quotes": ["renews for one year at a time"],
        },
        liability_cap={"present": True, "amount": "$1,000", "quotes": ["not exceed $1,000"]},
    )
    assert problems == []
    assert data.parties.value == ["Acme, Inc.", "Beta LLC"]
    assert data.expiration_date.value == date(2019, 5, 8)
    assert data.governing_law.value == "Nevada"
    assert data.renewal_term.value.count == 1
    assert (data.liability_cap.value, data.liability_cap.amount) == ("yes", "$1,000")


def test_an_invented_quote_removes_the_value():
    data, problems = run(governing_law={"value": "Ohio", "quotes": ["governed by Ohio law"]})
    assert data.governing_law == FieldResult[str]()
    assert len(problems) == 2


def test_a_value_without_a_quote_is_removed():
    data, problems = run(liability_cap={"present": True, "amount": "$1,000"})
    assert (data.liability_cap.value, data.liability_cap.amount) == (None, None)
    assert "no supporting quote" in problems[0]


def test_an_invented_amount_is_removed_but_the_cap_stays():
    cap = {"present": True, "amount": "$9,000", "quotes": ["not exceed $1,000"]}
    data, problems = run(liability_cap=cap)
    assert (data.liability_cap.value, data.liability_cap.amount) == ("yes", None)
    assert len(problems) == 1


def test_a_bad_date_keeps_the_quote():
    data, problems = run(agreement_date={"date": "2014-05", "quotes": [MADE_ON]})
    assert (data.agreement_date.value, data.agreement_date.quotes) == (None, [MADE_ON])
    assert len(problems) == 1


def test_a_term_from_an_unknown_date_is_not_guessed():
    expiration = {"term": {"count": 5, "unit": "year"}, "quotes": [TERM]}
    for starts in (None, "agreement_date"):  # not given, or given but that date is null
        data, problems = run(expiration_date={**expiration, "term_starts": starts})
        assert (data.expiration_date.value, data.expiration_date.quotes) == (None, [TERM])
        assert problems == []


@pytest.mark.parametrize("count", [0, -1, 99999])
def test_an_impossible_term_is_reported(count):
    data, problems = run(
        agreement_date={"date": "2014-05-08", "quotes": [MADE_ON]},
        expiration_date={
            "term": {"count": count, "unit": "year"},
            "term_starts": "agreement_date",
            "quotes": [TERM],
        },
    )
    assert data.expiration_date.value is None
    assert len(problems) == 1


def test_missing_keys_are_rejected():
    with pytest.raises(ValidationError):
        Extraction.model_validate({"parties": {"names": [], "quotes": []}})


def test_a_result_cannot_hold_a_value_without_a_quote():
    with pytest.raises(ValidationError):
        FieldResult[str](value="Nevada")


def test_a_party_that_is_not_in_the_contract_is_dropped():
    data, problems = run(parties={"names": ["Acme, Inc.", "Gamma Ltd"], "quotes": ["Acme, Inc."]})
    assert data.parties.value == ["Acme, Inc."]
    assert problems == ["parties: this name is not in the contract: 'Gamma Ltd'"]


def test_a_real_quote_that_names_no_party_is_not_enough():
    data, problems = run(parties={"names": ["Acme, Inc."], "quotes": [MADE_ON]})
    assert data.parties.value is None
    assert problems == ["parties: no quote names any of the parties"]


def test_a_term_in_the_wrong_unit_is_refused():
    data, problems = run(
        renewal_term={
            "term": {"count": 1, "unit": "month"},
            "quotes": ["renews for one year at a time"],
        }
    )
    assert data.renewal_term.value is None
    assert problems == ["renewal_term: the quote does not mention months"]
