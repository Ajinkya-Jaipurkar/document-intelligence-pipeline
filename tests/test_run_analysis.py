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


def test_a_stopped_run_continues_where_it_left_off(monkeypatch, tmp_path):
    from evaluation import run as runner
    from evaluation.labels import Contract
    from tests.test_extraction import GOOD, FakeProvider
    from tests.test_validation import TEXT

    fields = Contract.__dataclass_fields__
    contracts = [Contract(**{**dict.fromkeys(fields), "id": name}) for name in "abc"]
    provider = FakeProvider(GOOD, GOOD, GOOD)
    monkeypatch.setattr(runner, "DATABASE", tmp_path / "results.duckdb")
    monkeypatch.setattr(runner, "provider_from_env", lambda model: provider)
    monkeypatch.setattr(runner, "contract_text", lambda contract: TEXT)

    run_id = runner.run(contracts[:2], "dev", "fake", "v1")
    runner.finish(run_id, contracts)
    store = runner.Store(runner.DATABASE)
    assert [row["contract_id"] for row in store.extractions(run_id)] == ["a", "b", "c"]
    assert len(provider.prompts) == 3
