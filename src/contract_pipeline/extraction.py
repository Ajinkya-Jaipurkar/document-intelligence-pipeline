"""Ask the LLM for the fields, check its answer, and let it correct mistakes a few times."""

from dataclasses import dataclass, field
from importlib.resources import files

from pydantic import ValidationError

from contract_pipeline.grounding import SourceText
from contract_pipeline.providers import Provider, Reply
from contract_pipeline.schema import ContractData, Extraction
from contract_pipeline.tracing import llm_span
from contract_pipeline.validation import validate

MAX_ATTEMPTS = 3
DEFAULT_PROMPT = "v1"


class ExtractionError(RuntimeError):
    """No attempt gave an answer in the required format."""

    def __init__(self, message: str, replies: list[Reply]):
        super().__init__(message)
        self.replies = replies


@dataclass
class ExtractionResult:
    data: ContractData
    problems: list[str]  # what still failed a check; those values are already null
    replies: list[Reply] = field(default_factory=list)  # one per attempt


def build_prompt(text: str, version: str = DEFAULT_PROMPT) -> str:
    rules = files("contract_pipeline.prompts").joinpath(f"{version}.txt").read_text("utf-8")
    return f"{rules}\n<contract>\n{text}\n</contract>\n"


def ask_again(prompt: str, answer: str, problems: list[str]) -> str:
    listed = "\n".join(f"- {problem}" for problem in problems)
    return (
        f"{prompt}\nYour previous answer was:\n{answer}\n\nIt failed these checks:\n{listed}\n\n"
        "Return the full answer again with these problems fixed. If the contract does not "
        "support a value, return null for it. Do not invent a quote."
    )


def extract(
    text: str,
    provider: Provider,
    prompt_version: str = DEFAULT_PROMPT,
    max_attempts: int = MAX_ATTEMPTS,
) -> ExtractionResult:
    source = SourceText(text)
    first_prompt = prompt = build_prompt(text, prompt_version)
    schema = Extraction.model_json_schema()
    replies: list[Reply] = []
    best: tuple[ContractData, list[str]] | None = None

    for attempt in range(1, max_attempts + 1):
        with llm_span(provider.model, prompt, attempt) as record:
            reply = provider.complete(prompt, schema)
            record(reply)
        replies.append(reply)
        try:
            data, problems = validate(Extraction.model_validate_json(reply.text), source)
        except ValidationError as error:
            problems = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()]
        else:
            if best is None or len(problems) < len(best[1]):
                best = data, problems
            if not problems:
                break
        prompt = ask_again(first_prompt, reply.text, problems)

    if best is None:
        raise ExtractionError(f"No valid answer in {max_attempts} attempts: {problems}", replies)
    return ExtractionResult(*best, replies)
