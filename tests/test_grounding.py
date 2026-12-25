import pytest

from contract_pipeline.grounding import SourceText

TEXT = (
    "Each Party shall not be liable for more than $1.5 million, or 5% of fees.\n"
    "THIS AGREEMENT  is  made on May 8,\n2014 by \u201cAcme\u201d and Beta\u2019s o\ufb03ce."
)


@pytest.mark.parametrize(
    "quote",
    [
        "This Agreement is made on May 8, 2014",  # case, spacing and line breaks
        '"Acme" and Beta\'s office',  # curly quotes and the ffi ligature
        "$1.5 million",
        "party",
    ],
)
def test_found(quote):
    assert SourceText(TEXT).find(quote)


@pytest.mark.parametrize(
    "quote",
    [
        "Each Party shall be liable",  # a dropped "not"
        "$15 million",
        "1,5 million",
        "5 of fees",  # lost the %
        "art",  # inside "Party"
        "made on ... by Acme",  # stitched together
        "",
        "...",
    ],
)
def test_not_found(quote):
    assert SourceText(TEXT).find(quote) is None


def test_returns_the_place_in_the_original_text():
    start, end = SourceText(TEXT).find("made on May 8, 2014")
    assert TEXT[start:end] == "made on May 8,\n2014"


def test_skips_a_partial_word_and_finds_the_later_whole_word():
    assert SourceText("party art").find("art") == (6, 9)


def test_a_section_number_stuck_to_a_word_is_a_word_break():
    assert SourceText("law.\n11.1This Agreement").find("This Agreement") == (9, 23)


def test_part_of_a_number_is_not_found():
    assert SourceText("pay $1,0005").find("$1,000") is None
