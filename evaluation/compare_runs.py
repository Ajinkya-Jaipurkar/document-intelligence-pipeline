"""Compare stored runs over the same contracts: quality, cost and latency.

Run: uv run python -m evaluation.compare_runs RUN_A RUN_B
"""

import argparse
import statistics

from contract_pipeline.schema import ContractData
from contract_pipeline.storage import Store
from evaluation.labels import FIELDS, load_contracts
from evaluation.metrics import Scores, interval, macro_f1, percent, score_contract, total
from evaluation.run import DATABASE, cost


def difference(first: list[Scores], second: list[Scores]) -> tuple[float, float, float]:
    """Second minus first in average F1, with a paired 95% interval.

    Both runs are redrawn with the same contracts, so hard contracts do not blur the difference.
    """
    pairs = list(zip(first, second, strict=True))

    def gain(sample) -> float:
        return macro_f1([b for _, b in sample]) - macro_f1([a for a, _ in sample])

    return gain(pairs), *interval(pairs, gain)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_ids", nargs=2)
    args = parser.parse_args()

    labels = {c.id: c.labels for c in load_contracts()}
    store = Store(DATABASE)
    runs = [(store.run(r), store.extractions(r)) for r in args.run_ids]
    store.close()
    ids = [[row["contract_id"] for row in rows] for _, rows in runs]
    if ids[0] != ids[1]:
        raise SystemExit("The runs cover different contracts.")
    scores = [
        [score_contract(labels[r["contract_id"]], r["data"] or ContractData()) for r in rows]
        for _, rows in runs
    ]

    def line(name: str, values) -> str:
        return f"| {name} | " + " | ".join(values) + " |"

    print(line("", [f"{run['model']}, prompt {run['prompt_version']}" for run, _ in runs]))
    print("|---|---|---|")
    for field in FIELDS:
        print(line(f"{field} F1", [percent(total(s, field, "value").f1) for s in scores]))
    print(line("**Average F1**", [f"**{macro_f1(s):.1%}**" for s in scores]))
    nulls = [[s[f].null_correct for s in run for f in FIELDS] for run in scores]
    print(
        line(
            "Correct nulls", [f"{n.count(True)} of {n.count(True) + n.count(False)}" for n in nulls]
        )
    )
    quotes = [
        statistics.mean(total(s, f, "quote").f1 or 0 for f in FIELDS if f != "parties")
        for s in scores
    ]
    print(line("Average quote F1", map(percent, quotes)))
    money = [
        cost(run["model"], *(sum(r[k] for r in rows) for k in ("input_tokens", "output_tokens")))
        for run, rows in runs
    ]
    print(line("Cost per contract, paid price", [f"${m / len(ids[0]):.4f}" for m in money]))
    seconds = [[r["seconds"] for r in rows] for _, rows in runs]
    print(line("Median seconds", [f"{statistics.median(s):.1f}" for s in seconds]))
    print(
        line("Slowest 5%, seconds", [f"{statistics.quantiles(s, n=20)[-1]:.1f}" for s in seconds])
    )
    print(
        line(
            "Contracts retried", [str(sum(len(r["replies"]) > 1 for r in rows)) for _, rows in runs]
        )
    )
    gain, low, high = (100 * value for value in difference(*scores))
    print(f"\nChange in average F1: {gain:+.1f} points, 95% interval {low:+.1f} to {high:+.1f}")


if __name__ == "__main__":
    main()
