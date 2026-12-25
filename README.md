# Contract pipeline

Turns legal contracts into validated, structured JSON, with a supporting quote for every value.

**Status:** milestone 4 (scorer and regex baseline). No LLM has been run yet.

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
