"""Choose the fixed dev and test contracts.

Run: uv run python -m evaluation.splits

Related contracts (same filing company, or largely the same text) are grouped and only one per
group can be chosen, so nothing we tune on in dev has a near-copy in test.
"""

import json
import random
import re
from pathlib import Path

from evaluation.labels import Contract, load_contracts

SPLITS = Path(__file__).resolve().parents[1] / "splits"
SEED = 42
DEV_SIZE = 50
TEST_SIZE = 100
NEAR_COPY = 0.5  # share of the shorter contract's 8-word sequences found in the other


def filer(contract_id: str) -> str:
    """Company part of the file name: the text before the filing date or ' - '."""
    name = re.split(r"_\d{2}_\d{2}_\d{4}|_\d{8}|\s-\s", contract_id, maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]", "", name.lower())


def shingles(text: str, size: int = 8) -> set[int]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {hash(tuple(words[i : i + size])) for i in range(max(1, len(words) - size + 1))}


def group_related(contracts: list[Contract]) -> list[list[Contract]]:
    """Group contracts that share a filer or most of their text, directly or through others."""
    parent = list(range(len(contracts)))

    def find(i: int) -> int:
        while parent[i] != i:
            i = parent[i]
        return i

    filers = [filer(c.id) for c in contracts]
    sets = [shingles(c.text) for c in contracts]
    for i in range(len(contracts)):
        for j in range(i):
            same_filer = filers[i] == filers[j]
            shorter = min(len(sets[i]), len(sets[j]))
            if same_filer or len(sets[i] & sets[j]) >= NEAR_COPY * shorter:
                parent[find(i)] = find(j)

    groups: dict[int, list[Contract]] = {}
    for i, contract in enumerate(contracts):
        groups.setdefault(find(i), []).append(contract)
    return list(groups.values())


def spread(items: list[Contract], count: int) -> list[Contract]:
    """Take evenly spaced items, so a list sorted by type keeps its mix of types."""
    return [items[i * len(items) // count] for i in range(count)]


def choose(groups: list[list[Contract]], seed: int = SEED) -> tuple[list[str], list[str]]:
    rng = random.Random(seed)
    candidates = [rng.choice(group) for group in groups]
    rng.shuffle(candidates)
    candidates.sort(key=lambda c: c.contract_type)  # stable: order within a type stays random
    chosen = spread(candidates, DEV_SIZE + TEST_SIZE)
    dev = spread(chosen, DEV_SIZE)
    dev_ids = {c.id for c in dev}
    return sorted(dev_ids), sorted(c.id for c in chosen if c.id not in dev_ids)


def load_split(name: str) -> list[str]:
    return json.loads((SPLITS / f"{name}.json").read_text(encoding="utf-8"))


def main() -> None:
    groups = group_related(load_contracts())
    dev, test = choose(groups)
    SPLITS.mkdir(exist_ok=True)
    for name, ids in (("dev", dev), ("test", test)):
        path = SPLITS / f"{name}.json"
        if path.exists() and load_split(name) != ids:
            raise SystemExit(f"{path} is frozen and differs from this result. Not overwriting it.")
        path.write_text(json.dumps(ids, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(groups)} groups of related contracts -> {len(dev)} dev, {len(test)} test")


if __name__ == "__main__":
    main()
