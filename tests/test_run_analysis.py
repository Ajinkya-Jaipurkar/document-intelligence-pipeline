import pytest

from evaluation.compare_runs import difference
from evaluation.errors import kind
from evaluation.labels import FIELDS
from evaluation.metrics import Counts, Score

RIGHT = Score(Counts(tp=1), None, None)
MISSED = Score(Counts(fn=1), None, None)


def contract(score):
    return dict.fromkeys(FIELDS, score)


def test_identical_runs_have_no_difference():
    run = [contract(RIGHT), contract(MISSED)] * 5
    assert difference(run, run) == (0, 0, 0)


def test_a_better_second_run_gives_a_positive_difference():
    gain, low, high = difference([contract(MISSED)] * 5, [contract(RIGHT)] * 5)
    assert (gain, low, high) == (1, 1, 1)


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (RIGHT, None),
        (Score(None, None, None), None),
        (MISSED, "missed"),
        (Score(Counts(fp=1, fn=1), None, None), "wrong value"),
        (Score(Counts(fp=1), None, False), "value where the label has none"),
        (Score(Counts(tp=2, fp=1), None, None), "extra value"),
    ],
)
def test_kind_of_mistake(score, expected):
    assert kind(score) == expected
