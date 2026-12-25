"""The HTTP service: upload a contract PDF, get checked JSON back.

Run: uv run uvicorn contract_pipeline.api:create_app --factory
"""

import logging
import os
import tempfile
import threading
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.resources import files
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from pypdfium2 import PdfiumError

from contract_pipeline.extraction import DEFAULT_PROMPT, ExtractionError, extract
from contract_pipeline.parsing import DEFAULT_PARSER, PARSERS, NoTextError
from contract_pipeline.providers import Provider, ProviderError, provider_from_env
from contract_pipeline.schema import ContractData
from contract_pipeline.storage import Store
from contract_pipeline.tracing import contract_span, start_tracing

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # the model that was evaluated
MAX_BYTES = 20 * 1024 * 1024
MAX_CHARACTERS = 1_000_000  # the longest CUAD contract we tried has 266,213

log = logging.getLogger("uvicorn.error")


class ExtractionResponse(BaseModel):
    id: str
    data: ContractData
    problems: list[str]  # checks that still failed; those values are null
    model: str
    prompt_version: str
    attempts: int


def read_pdf(content: bytes, lock: threading.Lock) -> str:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as file:
        file.write(content)
        file.flush()
        try:
            with lock:  # PDFium must not be used by two threads at once
                text = PARSERS[DEFAULT_PARSER](Path(file.name)).text
        except NoTextError as error:
            raise HTTPException(422, str(error)) from None
        except PdfiumError:
            raise HTTPException(422, "The PDF is damaged or password-protected.") from None
    if len(text) > MAX_CHARACTERS:
        raise HTTPException(413, f"The contract is longer than {MAX_CHARACTERS:,} characters.")
    return text


def create_app(provider: Provider | None = None, database: Path | str | None = None) -> FastAPI:
    """Tests pass a fake provider. Otherwise everything comes from the environment."""
    provider = provider or provider_from_env(os.getenv("LLM_MODEL") or DEFAULT_MODEL)
    database = database or os.getenv("DATABASE", "data/api.duckdb")
    pdf_lock, store_lock = threading.Lock(), threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if endpoint := os.getenv("PHOENIX_ENDPOINT"):
            start_tracing(endpoint=endpoint)
        Path(database).parent.mkdir(parents=True, exist_ok=True)
        app.state.store = Store(database)
        app.state.run_id = app.state.store.start_run(
            provider.model, DEFAULT_PROMPT, "api", os.getenv("CODE_VERSION", "")
        )
        yield
        app.state.store.close()

    app = FastAPI(title="Contract pipeline", lifespan=lifespan)

    page = files("contract_pipeline").joinpath("upload.html").read_text("utf-8")

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def upload_page() -> str:
        return page

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "model": provider.model}

    # A plain "def", so FastAPI runs it in a thread and a slow LLM call does not block others.
    @app.post("/extract")
    def extract_contract(file: Annotated[UploadFile, File()]) -> ExtractionResponse:
        content = file.file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise HTTPException(413, f"The file is larger than {MAX_BYTES // 1024**2} MB.")
        if not content.startswith(b"%PDF-"):
            raise HTTPException(415, "Upload a PDF file.")
        text = read_pdf(content, pdf_lock)

        contract_id = uuid.uuid4().hex
        store, run_id = app.state.store, app.state.run_id
        try:
            with contract_span(contract_id):
                result = extract(text, provider)
        except ExtractionError as error:
            with store_lock:
                store.save_error(run_id, contract_id, str(error), error.replies)
            raise HTTPException(502, "The LLM gave no valid answer. Try again.") from None
        except ProviderError as error:
            # The details go to our log only: they are of no use to the caller.
            log.error("LLM call failed: %s", error)
            raise HTTPException(503, "The LLM service is not available. Try later.") from None
        with store_lock:
            store.save(run_id, contract_id, result)
        return ExtractionResponse(
            id=contract_id,
            data=result.data,
            problems=result.problems,
            model=provider.model,
            prompt_version=DEFAULT_PROMPT,
            attempts=len(result.replies),
        )

    return app
