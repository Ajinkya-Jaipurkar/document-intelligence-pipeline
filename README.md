# Contract pipeline

Upload a contract PDF and get eight checked facts back as JSON, each with the sentence that proves it.
If the contract does not say something, the answer is `null`.

Fields: parties, agreement date, effective date, expiration date, governing law, renewal term,
termination for convenience, liability cap.

## Results

100 test contracts from [CUAD](https://zenodo.org/records/4595826), scored once after the prompt and
code were frozen:

| | Regex baseline | LLM pipeline |
|---|---|---|
| **Average F1** (95% interval) | 53% (48% to 57%) | **88%** (85% to 91%) |
| Correct nulls | 202 of 230 | 212 of 230 |
| Median seconds per contract | under 0.1 | 4.5 |
| Cost per contract, paid prices | none | $0.0091 |

| Field | Precision | Recall | F1 |
|---|---|---|---|
| Governing law | 96% | 93% | 95% |
| Renewal term | 100% | 88% | 93% |
| Agreement date | 92% | 88% | 90% |
| Liability cap | 93% | 88% | 90% |
| Parties | 90% | 85% | 87% |
| Effective date | 92% | 82% | 87% |
| Expiration date | 88% | 77% | 82% |
| Termination for convenience | 83% | 78% | 81% |

The model is `gemini-3.5-flash-lite`. More detail: [full results](docs/results.md),
[error analysis](docs/error_analysis.md), [matching rules](docs/matching_rules.md) and
[decisions](docs/decisions.md).

## How it works

```mermaid
flowchart TD
    pdf[Contract PDF] --> api[FastAPI: POST /extract]
    api --> parse[Read the text with pypdfium2]
    parse --> llm[LLM fills in a fixed JSON schema]
    llm --> check{Format valid and<br/>every quote in the contract?}
    check -- "No: send back the reasons,<br/>at most 3 attempts" --> llm
    check -- Yes --> clean[Clean names and dates,<br/>compute the expiration date]
    check -- "Still failing" --> null[That value becomes null]
    clean --> json[JSON with quotes]
    null --> json
    json --> db[(DuckDB)]
    llm -. traces .-> phoenix[Arize Phoenix]
```

## Run the service

Needs Docker on Linux x86-64, including WSL 2 on Windows.

1. Copy `.env.example` to `.env` and fill in the provider (`gemini`) and key. Never put a key in
   `.env.example`, because Git tracks that file.
2. Create the local keys for Phoenix, once: `sh scripts/phoenix_env.sh`
3. Start both containers: `docker compose up --build`
4. Open http://localhost:8000, choose a PDF and select **Extract**.

Or use the API:

```
curl -F "file=@contract.pdf;type=application/pdf" http://localhost:8000/extract
```

Shortened answer:

```json
{
  "id": "99a32db0eb5a4c5...",
  "data": {
    "expiration_date": {
      "value": "2022-05-17",
      "quotes": ["This contract shall remain in effect initially for the five (5) year term ..."]
    },
    "liability_cap": {"value": null, "quotes": [], "amount": null}
  },
  "problems": [],
  "attempts": 1
}
```

- API reference: http://localhost:8000/docs
- See each prompt and answer in Phoenix: http://localhost:6006. Sign in as `admin@localhost` with the
  password `admin`. Phoenix then asks for a new one.
- Both ports are open to your own computer only, because the API has no login.

## Develop

Needs [uv](https://docs.astral.sh/uv/).

```
uv sync --extra tracing
uv run pytest -m "not data and not gpu"   # no downloads, no GPU, no LLM calls
uv run uvicorn contract_pipeline.api:create_app --factory
```

- `uv sync --extra docling` adds Docling and PyTorch for the parser comparison (several GB).
- On WSL 2, set `UV_PROJECT_ENVIRONMENT` to a folder on the Linux disk, such as
  `~/.venvs/contract-pipeline`. Installing under `/mnt/` is much slower.

## Repeat the evaluation

CUAD v1 is by The Atticus Project, CC BY 4.0. The data is not stored in this repository. The dev and
test contracts are fixed in `splits/`.

```
uv run python -m evaluation.download            # 106 MB, checksum verified
uv run python -m evaluation.baseline            # regex baseline on dev

# LLM runs. --estimate shows the cost without calling the LLM. --trace sends traces to Phoenix.
uv run python -m evaluation.run --model gemini-3.5-flash-lite --limit 5 --estimate
uv run python -m evaluation.run --model gemini-3.5-flash-lite --limit 5
uv run python -m evaluation.run --resume RUN_ID         # finish a run that stopped
uv run python -m evaluation.errors RUN_ID               # list the mistakes
uv run python -m evaluation.compare_runs RUN_A RUN_B    # compare two setups
```

The regex baseline also runs in a container: `docker compose run --rm evaluate`

## Limits

- It is a research project, not legal advice.
- Scanned contracts are refused: there is no OCR.
- A quote is proven to be in the contract, not to support the answer.
- Contracts are sent to the LLM provider. Google may use free-tier content to improve its products,
  so use only public contracts with a free key.
- Uploads and answers are kept as traces in Phoenix, and answers in DuckDB, in local Docker volumes.

## Folders

| Folder | Contents |
|---|---|
| `src/contract_pipeline/` | The product: parsing, extraction, checks, storage, API |
| `evaluation/` | Labels, splits, scoring, runs and comparisons |
| `splits/` | The fixed dev and test contract lists |
| `docs/` | Results, error analysis, matching rules, decisions |
| `tests/` | Tests, with a fake LLM |

## Licence

The code is under the [MIT licence](LICENSE). CUAD, including the short passages quoted in `docs/`, is
by The Atticus Project under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
