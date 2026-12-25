from datetime import date

import pytest

from contract_pipeline.normalize import add_duration, clean_law, clean_party, parse_date
from contract_pipeline.schema import Duration


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2014-05-08", date(2014, 5, 8)),
        ("May 8, 2014", date(2014, 5, 8)),
        ("Nov. 02, 2019", date(2019, 11, 2)),
        ("December 1st, 2015", date(2015, 12, 1)),
        ("8th day of May, 2014", date(2014, 5, 8)),
        ("5/8/2014", None),  # ambiguous
        ("May 2014", None),
        ("2014-02-30", None),
        ("____ 2020", None),
        ("", None),
    ],
)
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    ("start", "count", "unit", "expected"),
    [
        (date(2014, 2, 10), 5, "year", date(2019, 2, 10)),  # the example in CUAD's README
        (date(2020, 2, 29), 1, "year", date(2021, 2, 28)),
        (date(2020, 1, 31), 1, "month", date(2020, 2, 29)),
        (date(2020, 11, 30), 3, "month", date(2021, 2, 28)),
        (date(2020, 12, 1), 12, "month", date(2021, 12, 1)),
        (date(2020, 12, 25), 10, "day", date(2021, 1, 4)),
        (date(2020, 1, 1), 2, "week", date(2020, 1, 15)),
    ],
)
def test_add_duration(start, count, unit, expected):
    assert add_duration(start, Duration(count=count, unit=unit)) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ('ACME,  Inc. ("Company")', "ACME, Inc."),
        ("ACME, Inc. (\u201cCompany\u201d);", "ACME, Inc."),
        ("SAP (AFRICA) (PTY) LIMITED", "SAP (AFRICA) (PTY) LIMITED"),
    ],
)
def test_clean_party(name, expected):
    assert clean_party(name) == expected


@pytest.mark.parametrize(
    ("place", "expected"),
    [
        ("the laws of the State of New York", "New York"),
        ("Commonwealth of Virginia.", "Virginia"),
        ("New York", "New York"),
        ("People's Republic of China", "People's Republic of China"),
        ("District of Columbia", "District of Columbia"),
    ],
)
def test_clean_law(place, expected):
    assert clean_law(place) == expected
