import json

import pytest

from contract_pipeline.extraction import ExtractionError, build_prompt, extract
from contract_pipeline.providers import ProviderError, Reply, provider_from_env, with_retries
from contract_pipeline.storage import Store
from tests.test_validation import EMPTY, TEXT

GOOD = {**EMPTY, "governing_law": {"value": "Nevada", "quotes": ["laws of the State of Nevada"]}}
INVENTED = {**EMPTY, "governing_law": {"value": "Ohio", "quotes": ["governed by Ohio law"]}}


class FakeProvider:
    """Gives prepared answers in order and remembers the prompts."""

    model = "fake"

    def __init__(self, *answers):
        self.answers = [a if isinstance(a, str) else json.dumps(a) for a in answers]
        self.prompts = []

    def complete(self, prompt, schema):
        self.prompts.append(prompt)
        return Reply(self.answers[len(self.prompts) - 1], 100, 10, 0.5)


def test_a_good_answer_needs_one_call():
    provider = FakeProvider(GOOD)
    result = extract(TEXT, provider)
    assert result.data.governing_law.value == "Nevada"
    assert (result.problems, len(result.replies)) == ([], 1)
    assert TEXT in provider.prompts[0]


@pytest.mark.parametrize("bad", ["not json", "{}", INVENTED])
def test_a_bad_answer_is_sent_back_with_the_reason(bad):
    provider = FakeProvider(bad, GOOD)
    result = extract(TEXT, provider)
    assert result.data.governing_law.value == "Nevada"
    assert len(result.replies) == 2
    assert "failed these checks" in provider.prompts[1]


def test_an_invented_quote_is_named_in_the_retry():
    provider = FakeProvider(INVENTED, GOOD)
    extract(TEXT, provider)
    assert "'governed by Ohio law'" in provider.prompts[1]


def test_it_stops_at_the_limit_and_the_unsupported_value_is_null():
    result = extract(TEXT, FakeProvider(INVENTED, INVENTED, INVENTED, GOOD))
    assert len(result.replies) == 3
    assert result.data.governing_law.value is None
    assert result.problems


def test_a_worse_retry_does_not_replace_a_better_answer():
    worse = {**INVENTED, "parties": {"names": ["Nobody"], "quotes": ["Nobody Ltd"]}}
    result = extract(TEXT, FakeProvider(INVENTED, worse, "not json"))
    assert len(result.problems) == 2


def test_no_valid_answer_at_all():
    with pytest.raises(ExtractionError) as error:
        extract(TEXT, FakeProvider("no", "no", "no"))
    assert len(error.value.replies) == 3


def test_the_prompt_keeps_the_contract_between_its_tags():
    assert build_prompt("CONTRACT TEXT").endswith("<contract>\nCONTRACT TEXT\n</contract>\n")


class ApiError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code


def failing(*statuses):
    remaining = list(statuses)

    def call():
        if remaining:
            raise ApiError(remaining.pop(0))
        return "ok"

    return call


def test_rate_limits_and_server_errors_are_retried():
    waits = []
    assert with_retries(failing(429, 503), waits=(1, 2, 3), sleep=waits.append) == "ok"
    assert waits == [1, 2]


def test_a_timeout_is_retried():
    answers = iter([TimeoutError(), "ok"])

    def call():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert with_retries(call, waits=(1,), sleep=lambda _: None) == "ok"


@pytest.mark.parametrize(("statuses", "slept"), [((400,), 0), ((429,) * 4, 3)])
def test_other_errors_and_too_many_retries_stop(statuses, slept):
    waits = []
    with pytest.raises(ProviderError):
        with_retries(failing(*statuses), waits=(1, 2, 3), sleep=waits.append)
    assert len(waits) == slept


def test_missing_settings_are_explained(monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda path: None)
    monkeypatch.setenv("LLM_PROVIDER", "")
    with pytest.raises(ProviderError, match="LLM_PROVIDER"):
        provider_from_env("any-model")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(ProviderError, match="LLM_API_KEY"):
        provider_from_env("any-model")


def test_store_returns_what_was_saved(tmp_path):
    path = tmp_path / "results.duckdb"
    result = extract(TEXT, FakeProvider(INVENTED, GOOD))
    store = Store(path)
    run_id = store.start_run("fake", "v1", "dev", "abc123")
    store.save(run_id, "contract-a", result)
    store.save_error(run_id, "contract-b", "no valid answer", [])
    store.close()

    store = Store(path)
    assert store.run(run_id)["model"] == "fake"
    first, second = store.extractions(run_id)
    assert first["data"] == result.data
    assert (first["input_tokens"], first["output_tokens"], first["seconds"]) == (200, 20, 1.0)
    assert len(first["replies"]) == 2
    assert (second["data"], second["error"]) == (None, "no valid answer")
    store.close()
