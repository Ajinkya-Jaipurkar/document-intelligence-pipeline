"""List every wrong value in a stored run, so mistakes can be read next to the contract.

Run: uv run python -m evaluation.errors RUN_ID [--field FIELD]
"""

import argparse
from collections import Counter

from contract_pipeline.schema import ContractData
from contract_pipeline.storage import Store
from evaluation.labels import FIELDS, load_contracts
from evaluation.metrics import Score, score_field
from evaluation.run import DATABASE


def kind(score: Score) -> str | None:
    """None if the value is right or is not scored."""
    value = score.value
    if value is None or not (value.fp or value.fn):
        return None
    if score.null_correct is False:
        return "value where the label has none"
    if value.fp and value.fn:
        return "wrong value"
    return "extra value" if value.fp else "missed"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_id")
    parser.add_argument("--field", choices=FIELDS)
    args = parser.parse_args()

    store = Store(DATABASE)
    rows = store.extractions(args.run_id)
    store.close()
    labels = {c.id: c.labels for c in load_contracts()}
    counts = Counter()
    for field in [args.field] if args.field else FIELDS:
        for row in rows:
            label = labels[row["contract_id"]][field]
            result = getattr(row["data"] or ContractData(), field)
            problem = kind(score_field(field, label, result))
            if problem is None:
                continue
            counts[field, problem] += 1
            print(f"\n[{field}] {problem}: {row['contract_id']}")
            print(f"  label: {label.value!r}  {[q[:300] for q in label.quotes[:3]]}")
            print(f"  ours:  {result.value!r}  {[q[:300] for q in result.quotes[:3]]}")
    print()
    for (field, problem), count in counts.items():
        print(f"{field}: {count} x {problem}")


if __name__ == "__main__":
    main()
