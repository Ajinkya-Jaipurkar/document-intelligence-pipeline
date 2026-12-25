"""Keep every run in one DuckDB file, so each reported number can be traced back."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from contract_pipeline.extraction import ExtractionResult
from contract_pipeline.providers import Reply
from contract_pipeline.schema import ContractData

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, started_at TIMESTAMPTZ, model TEXT, prompt_version TEXT,
    split TEXT, code_version TEXT
);
CREATE TABLE IF NOT EXISTS extractions (
    run_id TEXT, contract_id TEXT,
    data JSON,          -- null if the extraction failed
    problems JSON,      -- checks that still failed after the last attempt
    replies JSON,       -- raw text of every attempt
    input_tokens BIGINT, output_tokens BIGINT, seconds DOUBLE, error TEXT,
    PRIMARY KEY (run_id, contract_id)
);
"""


class Store:
    def __init__(self, path: Path | str):
        self._db = duckdb.connect(str(path))
        self._db.execute(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def start_run(self, model: str, prompt_version: str, split: str, code_version: str) -> str:
        run_id = uuid.uuid4().hex[:8]
        self._db.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?)",
            [run_id, datetime.now(UTC), model, prompt_version, split, code_version],
        )
        return run_id

    def save(self, run_id: str, contract_id: str, result: ExtractionResult) -> None:
        data = result.data.model_dump_json()
        self._insert(run_id, contract_id, data, result.problems, result.replies, None)

    def save_error(self, run_id: str, contract_id: str, error: str, replies: list[Reply]) -> None:
        self._insert(run_id, contract_id, None, [], replies, error)

    def _insert(self, run_id, contract_id, data, problems, replies: list[Reply], error) -> None:
        self._db.execute(
            "INSERT INTO extractions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                run_id,
                contract_id,
                data,
                json.dumps(problems),
                json.dumps([r.text for r in replies]),
                sum(r.input_tokens for r in replies),
                sum(r.output_tokens for r in replies),
                sum(r.seconds for r in replies),
                error,
            ],
        )

    def run(self, run_id: str) -> dict:
        return self._rows("SELECT * FROM runs WHERE run_id = ?", run_id)[0]

    def extractions(self, run_id: str) -> list[dict]:
        rows = self._rows("SELECT * FROM extractions WHERE run_id = ? ORDER BY contract_id", run_id)
        for row in rows:
            row["data"] = ContractData.model_validate_json(row["data"]) if row["data"] else None
            row["problems"] = json.loads(row["problems"])
            row["replies"] = json.loads(row["replies"])
        return rows

    def _rows(self, query: str, *values) -> list[dict]:
        cursor = self._db.execute(query, list(values))
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
