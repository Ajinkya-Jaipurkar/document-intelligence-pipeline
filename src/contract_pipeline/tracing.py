"""Optional tracing with Arize Phoenix, running locally.

Without start_tracing() the spans below do nothing, so the pipeline never depends on Phoenix.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from opentelemetry import trace

from contract_pipeline.providers import Reply

PHOENIX_URL = "http://localhost:6006/v1/traces"
_tracer = trace.get_tracer("contract_pipeline")


def start_tracing(project: str = "contract-pipeline", endpoint: str = PHOENIX_URL) -> None:
    """Send spans to Phoenix. Needs the "tracing" extra and `docker compose up -d phoenix`."""
    from phoenix.otel import register

    global _tracer
    # Not the global provider: FastAPI would then send its own spans for every health check.
    provider = register(
        project_name=project,
        endpoint=endpoint,
        batch=True,
        verbose=False,
        set_global_tracer_provider=False,
    )
    _tracer = provider.get_tracer("contract_pipeline")


@contextmanager
def contract_span(name: str) -> Iterator[None]:
    """Groups the attempts for one contract."""
    with _tracer.start_as_current_span(name, attributes={"openinference.span.kind": "CHAIN"}):
        yield


@contextmanager
def llm_span(model: str, prompt: str, attempt: int) -> Iterator[Callable[[Reply], None]]:
    # Phoenix reads these attribute names: github.com/Arize-ai/openinference
    attributes = {
        "openinference.span.kind": "LLM",
        "llm.model_name": model,
        "input.value": prompt,
        "metadata": f'{{"attempt": {attempt}}}',
    }
    with _tracer.start_as_current_span("extract fields", attributes=attributes) as span:

        def record(reply: Reply) -> None:
            span.set_attribute("output.value", reply.text)
            span.set_attribute("output.mime_type", "application/json")
            span.set_attribute("llm.token_count.prompt", reply.input_tokens)
            span.set_attribute("llm.token_count.completion", reply.output_tokens)

        yield record
