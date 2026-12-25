"""Run an LLM over dev or test contracts, store the results and score them.

Run:   uv run python -m evaluation.run --model MODEL --limit 5
Score: uv run python -m evaluation.run --report RUN_ID

--estimate shows the expected tokens and cost without calling the LLM.
--resume RUN_ID finishes a run that stopped early, for example at a rate limit. Contracts that
already have an answer are not run again.
"""

import argparse
import statistics
import subprocess
from pathlib import Path

from contract_pipeline.extraction import DEFAULT_PROMPT, ExtractionError, build_prompt, extract
from contract_pipeline.parsing import DEFAULT_PARSER, PARSERS
from contract_pipeline.providers import ProviderError, provider_from_env
from contract_pipeline.schema import ContractData
from contract_pipeline.storage import Store
from contract_pipeline.tracing import contract_span, start_tracing
from evaluation.download import CUAD
from evaluation.labels import Contract, load_contracts
from evaluation.metrics import metrics_table, score_contract
from evaluation.splits import load_split, spread

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data" / "results.duckdb"

# US dollars per million tokens (input, output) on the paid tier, from
# https://aistudio.google.com/docs/pricing on 25 December 2026. The free tier costs nothing.
PRICES = {
    "gemini-3.8-flash": (0.75, 3.75),  # rises to (1.50, 7.50) on 1 January 2027
    "gemini-3.6-flash": (0.75, 3.75),  # same rise
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.25, 1.50),
}
CHARACTERS_PER_TOKEN = 4  # Google's own rule of thumb, used only for estimates
OUTPUT_TOKENS = 2000  # assumed per contract, used only for estimates


def cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    per_input, per_output = PRICES[model]
    return (input_tokens * per_input + output_tokens * per_output) / 1_000_000


def choose_contracts(split: str, limit: int | None) -> list[Contract]:
    """The whole split, or a few contracts evenly spaced from the shortest to the longest."""
    by_id = {c.id: c for c in load_contracts()}
    contracts = sorted((by_id[i] for i in load_split(split)), key=lambda c: len(c.text))
    return spread(contracts, limit) if limit else contracts


def contract_text(contract: Contract) -> str:
    return PARSERS[DEFAULT_PARSER](CUAD / contract.pdf).text


def estimate(contracts: list[Contract], model: str, prompt_version: str) -> str:
    prompts = [build_prompt(contract_text(c), prompt_version) for c in contracts]
    tokens = sum(map(len, prompts)) // CHARACTERS_PER_TOKEN
    dollars = cost(model, tokens, OUTPUT_TOKENS * len(contracts))
    price = "unknown price" if dollars is None else f"about ${dollars:.2f} on the paid tier"
    return (
        f"{len(contracts)} contracts, about {tokens:,} input tokens, {price}, if nothing is retried"
    )


def code_version() -> str:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout

    changed = "+changes" if git("status", "--porcelain").strip() else ""
    return git("rev-parse", "--short", "HEAD").strip() + changed


def run(contracts: list[Contract], split: str, model: str, prompt_version: str) -> str:
    store = Store(DATABASE)
    run_id = store.start_run(model, prompt_version, split, code_version())
    store.close()
    return finish(run_id, contracts)


def finish(run_id: str, contracts: list[Contract]) -> str:
    """Run the contracts that have no answer yet, with the model and prompt of this run."""
    store = Store(DATABASE)
    details = store.run(run_id)
    prompt_version = details["prompt_version"]
    provider = provider_from_env(details["model"])
    done = {row["contract_id"] for row in store.extractions(run_id)}
    contracts = [c for c in contracts if c.id not in done]
    print(f"run {run_id}, {len(done)} already done", flush=True)
    for number, contract in enumerate(contracts, 1):
        with contract_span(contract.id):
            try:
                result = extract(contract_text(contract), provider, prompt_version)
            except ExtractionError as error:
                store.save_error(run_id, contract.id, str(error), error.replies)
                status = "FAILED: no valid answer"
            except ProviderError as error:
                store.close()
                raise SystemExit(f"Stopped at contract {number}, run {run_id}: {error}") from None
            else:
                store.save(run_id, contract.id, result)
                status = f"{len(result.replies)} attempt(s), {len(result.problems)} problem(s)"
        print(f"{number}/{len(contracts)} {contract.id[:50]}: {status}", flush=True)
    store.close()
    return run_id


def report(run_id: str) -> str:
    store = Store(DATABASE)
    details, rows = store.run(run_id), store.extractions(run_id)
    store.close()
    labels = {c.id: c.labels for c in load_contracts()}
    # A failed extraction counts as all nulls: the user got nothing.
    scores = [score_contract(labels[r["contract_id"]], r["data"] or ContractData()) for r in rows]
    tokens_in, tokens_out = (sum(r[k] for r in rows) for k in ("input_tokens", "output_tokens"))
    dollars = cost(details["model"], tokens_in, tokens_out)
    lines = [
        f"Run `{run_id}`: {details['model']}, prompt {details['prompt_version']}, "
        f"{len(rows)} {details['split']} contracts, code {details['code_version']}",
        "",
        f"- Median seconds per contract: {statistics.median(r['seconds'] for r in rows):.1f}",
        f"- Tokens: {tokens_in:,} in, {tokens_out:,} out",
        "- Cost per contract at paid prices: "
        + ("unknown" if dollars is None else f"${dollars / len(rows):.4f}"),
        f"- Contracts that needed a retry: {sum(len(r['replies']) > 1 for r in rows)}",
        f"- Contracts with a check still failing: {sum(bool(r['problems']) for r in rows)}",
        f"- Failed contracts: {sum(r['error'] is not None for r in rows)}",
        "",
        metrics_table(scores),
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--trace", action="store_true", help="send traces to a local Phoenix")
    parser.add_argument("--estimate", action="store_true", help="only show the expected cost")
    parser.add_argument("--report", metavar="RUN_ID", help="only score a stored run")
    parser.add_argument("--resume", metavar="RUN_ID", help="finish a run that stopped early")
    args = parser.parse_args()

    if args.resume:
        store = Store(DATABASE)
        split = store.run(args.resume)["split"]
        store.close()
        if args.trace:
            start_tracing()
        print(report(finish(args.resume, choose_contracts(split, args.limit))))
        return
    if args.report:
        print(report(args.report))
        return
    if not args.model:
        parser.error("--model is required")
    contracts = choose_contracts(args.split, args.limit)
    print(estimate(contracts, args.model, args.prompt))
    if args.estimate:
        return
    if args.trace:
        start_tracing()
    print(report(run(contracts, args.split, args.model, args.prompt)))


if __name__ == "__main__":
    main()
