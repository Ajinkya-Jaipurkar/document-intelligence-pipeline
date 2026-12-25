import re
from datetime import date

import pytest

from contract_pipeline.schema import Duration
from evaluation.matching import can_score, label_parties, same_party, same_passage, same_value


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ('Acme, Inc. ("Company"); Beta LLC ("Buyer")', ["Acme, Inc.", "Beta LLC"]),
        ('Acme Ltd ("A"); Beta AG ("B"); A and B (each a "Party")', ["Acme Ltd", "Beta AG"]),
        ('Acme Ltd ("A"); Beta AG ("B"); (A and B, a "Party")', ["Acme Ltd", "Beta AG"]),
        ('[ * * * ] ("Provider"); Beta AG', ["Beta AG"]),
        (
            'drkoop.com, inc."drkoop.com"; Shoppe Inc. "Sponsor"',
            ["drkoop.com, inc.", "Shoppe Inc."],
        ),
        ('SAP (AFRICA) (PTY) LIMITED ("SAP")', ["SAP (AFRICA) (PTY) LIMITED"]),
        ("Savings and Loan Association; Acme", ["Savings and Loan Association", "Acme"]),
    ],
)
def test_label_parties(label, expected):
    assert label_parties(label) == expected


@pytest.mark.parametrize(
    ("gold", "predicted", "expected"),
    [
        ("ACME, INC.", "Acme Inc", True),
        ("Peoria, L.L.C.", "Peoria LLC", True),
        ("Erchonia Corporation", "Erchonia Corp.", True),
        ("Mr. Zheng Qing and Ms. Chen Weijie", "Chen Weijie", True),
        ("Nuveen Investments, Inc.", "Nuveen Fund Advisors, LLC", False),
        ("Acme", "Beta", False),
    ],
)
def test_same_party(gold, predicted, expected):
    assert same_party(gold, predicted) is expected


@pytest.mark.parametrize(
    ("field", "label", "predicted", "expected"),
    [
        ("agreement_date", "2014-05-08", date(2014, 5, 8), True),
        ("agreement_date", "2014-05-08", date(2014, 5, 9), False),
        ("expiration_date", "perpetual", "perpetual", True),
        ("expiration_date", "perpetual", date(2014, 5, 8), False),
        ("expiration_date", "2014-05-08", "perpetual", False),
        ("governing_law", "New York; Massachussets", "Massachusetts", True),
        ("governing_law", "British Columbia, Canada", "Province of British Columbia", True),
        ("governing_law", "People's Republic of China", "China", True),
        ("governing_law", "District of Columbia", "British Columbia", False),
        ("governing_law", "Virginia", "West Virginia", False),
        ("renewal_term", "successive 1 year", Duration(count=12, unit="month"), True),
        ("renewal_term", "2 successive 10 years", Duration(count=10, unit="year"), True),
        ("renewal_term", "2 successive 10 years", Duration(count=2, unit="year"), False),
        ("renewal_term", "1 month", Duration(count=30, unit="day"), False),
        ("renewal_term", "Perpetual", "perpetual", True),
        ("liability_cap", "yes", "yes", True),
    ],
)
def test_same_value(field, label, predicted, expected):
    assert same_value(field, label, predicted) is expected


def test_labels_that_cannot_be_compared():
    assert not can_score("renewal_term", "7/22/2019; 7/22/2022")
    assert not can_score("parties", '[***] ("Buyer")')
    assert can_score("renewal_term", "successive 1 year")


def test_same_passage():
    sentence = "This Agreement is made as of June 21, 1999 by and between Acme and Beta"
    assert same_passage("June 21, 1999", sentence)
    assert not same_passage("June 22, 1999", sentence)
    assert not same_passage("June 21, 1999", sentence + " more" * 60)  # too long to be useful
    assert same_passage("may terminate at any time on notice", "may terminate at any time")
    assert not same_passage("may terminate at any time", "liability shall not exceed the fees")
    assert not same_passage(re.escape("..."), "")
