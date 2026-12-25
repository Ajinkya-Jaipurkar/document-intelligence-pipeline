from datetime import date

import pytest

from evaluation.download import CUAD
from evaluation.labels import FIELDS, file_key, load_contracts, make_label, parse_cuad_date


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("5/8/2014", date(2014, 5, 8)),
        ("1/1/98", date(1998, 1, 1)),
        ("12/31/44", date(2044, 12, 31)),
        ("[]/[]/2020", None),
        ("06/[]/2010", None),
        ("09/14/200[]", None),
        ("07/31/2000; 07/[]/2000", None),
        ("2/30/2020", None),
        ("", None),
    ],
)
def test_parse_cuad_date(answer, expected):
    assert parse_cuad_date(answer) == expected


@pytest.mark.parametrize(
    ("field", "answer", "quotes", "status", "value"),
    [
        ("agreement_date", "5/8/2014", ("May 8, 2014",), "present", "2014-05-08"),
        ("agreement_date", "[]/[]/2020", ("____ 2020",), "unresolved", None),
        ("agreement_date", "", (), "absent", None),
        ("expiration_date", "Perpetual", ("in perpetuity",), "present", "perpetual"),
        ("expiration_date", "", ("three years from Closing",), "unresolved", None),
        ("governing_law", "Nevada", ("laws of Nevada",), "present", "Nevada"),
        ("renewal_term", "successive [] years", ("renew for ** years",), "unresolved", None),
        ("liability_cap", "Yes", ("shall not exceed",), "present", "yes"),
        ("liability_cap", "No", (), "absent", None),
    ],
)
def test_make_label(field, answer, quotes, status, value):
    label = make_label(field, answer, quotes)
    assert (label.status, label.value) == (status, value)


def test_file_key_ignores_the_differences_found_in_cuad():
    assert file_key("KALLOINC_11.PDF'") == file_key("KALLOINC_11")
    assert file_key("MOELIS&CO.PDF") == file_key("MOELIS_CO.pdf")
    assert file_key("LECLANCH\u00c9.pdf") == file_key("LECLANCHE\u0301")


@pytest.mark.data
@pytest.mark.skipif(not CUAD.exists(), reason="CUAD not downloaded")
def test_real_labels_link_up():
    contracts = load_contracts()
    assert len(contracts) == 510
    assert len({c.pdf for c in contracts}) == 510
    for contract in contracts:
        assert (CUAD / contract.pdf).is_file()
        assert set(contract.labels) == set(FIELDS)
        for label in contract.labels.values():
            assert all(quote in contract.text for quote in label.quotes)
            assert label.status != "absent" or not label.quotes
            assert (label.value is not None) == (label.status == "present")
