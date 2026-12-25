# Contract pipeline

Turns legal contracts into validated, structured JSON, with a supporting quote for every value.

**Status:** milestone 0 (environment). No extraction or results yet.

## Setup

Runs on Linux x86-64, including WSL 2 on Windows. Needs [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run pytest
```

Without an NVIDIA GPU, run `uv run pytest -m "not gpu"`.

On WSL 2, set `UV_PROJECT_ENVIRONMENT` to a folder on the Linux disk, such as
`~/.venvs/contract-pipeline`. Installing under `/mnt/` is much slower.
