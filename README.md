# Contract pipeline

Turns legal contracts into validated, structured JSON, with a supporting quote for every value.

On 100 test contracts it averages **88% F1** (95% interval 85% to 91%), against 53% for a regex
baseline, at $0.0091 and 4.5 seconds of model time per contract. See the [results](docs/results.md)
and the [error analysis](docs/error_analysis.md).

**Status:** milestone 6 (evaluation). The API comes next.

## Setup

Runs on Linux x86-64, including WSL 2 on Windows. Needs [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest
```

To rerun the parser comparison, install Docling and PyTorch too (several GB): `uv sync --extra docling`.

Without an NVIDIA GPU, run `uv run pytest -m "not gpu"`.

On WSL 2, set `UV_PROJECT_ENVIRONMENT` to a folder on the Linux disk, such as
`~/.venvs/contract-pipeline`. Installing under `/mnt/` is much slower.

## Docker

```
docker compose run --rm evaluate   # regex baseline on dev, in a container
```

The image holds only Python, the locked packages and `src/`. Evaluation code and data are mounted.

## Data

[CUAD v1](https://zenodo.org/records/4595826) by The Atticus Project, CC BY 4.0. The data is not
stored in this repository.

```
uv run python -m evaluation.download   # 106 MB, checksum verified
uv run python -m evaluation.audit      # rebuilds docs/label_audit.md
```

The dev and test contracts are fixed in `splits/`. [Decisions](docs/decisions.md) explains how they
were chosen.

## Evaluation

[Matching rules](docs/matching_rules.md) defines how predictions are compared with the labels.

```
uv run python -m evaluation.baseline   # regex baseline on dev, writes docs/baseline_dev.md
```

### Run an LLM

Copy `.env.example` to `.env` and fill in the provider and key. Never put a key in `.env.example`,
because Git tracks that file.

```
uv run python -m evaluation.run --model gemini-3.5-flash-lite --limit 5 --estimate   # cost only
uv run python -m evaluation.run --model gemini-3.5-flash-lite --limit 5              # 5 dev contracts
uv run python -m evaluation.run --report RUN_ID                                     # score it again
uv run python -m evaluation.errors RUN_ID                                           # list its mistakes
uv run python -m evaluation.compare_runs RUN_A RUN_B                                # two setups
```

Results go to `data/results.duckdb`. To see each prompt and answer, install the extra with
`uv sync --extra tracing`, start `PHOENIX_TELEMETRY_ENABLED=false PHOENIX_HOST=127.0.0.1 uv run phoenix serve`,
add `--trace` to the run, and open http://localhost:6006.
