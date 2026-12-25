"""The LLM behind one small interface, so it can be swapped.

To add a provider: write a class with a `model` name and a `complete` method, and add it to
PROVIDERS.
"""

import os
import time
from dataclasses import dataclass
from typing import Protocol

RETRY_WAITS = (15, 30, 60)  # seconds, for rate limits, server errors and timeouts
TIMEOUT = 120  # seconds


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int  # includes thinking tokens, which are billed as output
    seconds: float  # the successful call only, without waiting for rate limits


class Provider(Protocol):
    model: str

    def complete(self, prompt: str, schema: dict) -> Reply:
        """Answer the prompt with JSON that follows the schema."""


class ProviderError(RuntimeError):
    """The LLM service refused or failed. The message never contains the API key."""


def with_retries(call, waits=RETRY_WAITS, sleep=time.sleep):
    """Repeat a call after a rate limit, server error or timeout. Other errors stop at once."""
    for wait in (*waits, None):
        try:
            return call()
        except Exception as error:
            status = getattr(error, "status_code", None) or getattr(error, "code", None)
            lost = "Timeout" in type(error).__name__ or "Connection" in type(error).__name__
            temporary = lost or status == 429 or (isinstance(status, int) and status >= 500)
            if not temporary or wait is None:
                message = f"{type(error).__name__}, status {status}: {str(error)[:300]}"
                raise ProviderError(message) from None
            sleep(wait)


class GeminiProvider:
    def __init__(self, model: str, api_key: str):
        from google import genai
        from google.genai import types

        self.model = model
        # We do the retries, so that waiting is not counted as model latency.
        no_retries = types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1))
        self._client = genai.Client(api_key=api_key, http_options=no_retries)

    def complete(self, prompt: str, schema: dict) -> Reply:
        return with_retries(lambda: self._call(prompt, schema))

    def _call(self, prompt: str, schema: dict) -> Reply:
        start = time.perf_counter()
        interaction = self._client.interactions.create(
            model=self.model,
            input=prompt,
            response_format={"type": "text", "mime_type": "application/json", "schema": schema},
            store=False,  # do not keep the request on Google's side for later retrieval
            timeout=TIMEOUT,
        )
        seconds = time.perf_counter() - start
        usage = interaction.usage
        return Reply(
            text=interaction.output_text or "",
            input_tokens=usage.total_input_tokens or 0,
            output_tokens=(usage.total_output_tokens or 0) + (usage.total_thought_tokens or 0),
            seconds=seconds,
        )


PROVIDERS = {"gemini": GeminiProvider}


def provider_from_env(model: str) -> Provider:
    """Build the provider named in .env."""
    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
    name, key = os.getenv("LLM_PROVIDER", ""), os.getenv("LLM_API_KEY", "")
    if name not in PROVIDERS:
        raise ProviderError(f"Set LLM_PROVIDER in .env to one of: {', '.join(PROVIDERS)}")
    if not key:
        raise ProviderError("Set LLM_API_KEY in .env")
    return PROVIDERS[name](model, key)
