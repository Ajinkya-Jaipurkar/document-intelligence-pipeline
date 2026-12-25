from pathlib import Path

import pytest

from evaluation.download import CUAD
from evaluation.labels import Contract, load_contracts
from evaluation.splits import choose, filer, group_related, load_split


def contract(contract_id: str, text: str) -> Contract:
    return Contract(contract_id, "Service", Path("x.pdf"), text, {})


def words(prefix: str, count: int = 50) -> str:
    return " ".join(f"{prefix}{i}" for i in range(count))


def test_filer():
    assert filer("MACY_S,INC_05_11_2020-EX-99.4-JOINT FILING AGREEMENT") == "macysinc"
    assert filer("ReedsInc_20191113_10-Q_EX-10.4_11888303_EX-10.4") == "reedsinc"
    assert filer("PACIRA PHARMACEUTICALS, INC. - A_R AGREEMENT") == "pacirapharmaceuticalsinc"


def test_same_filer_and_near_copies_are_grouped():
    a = contract("AAA_01_01_2000-X", words("a"))
    same_filer = contract("AAA_02_02_2001-Y", words("b"))
    near_copy = contract("BBB_01_01_2000-X", words("b") + " extra words at the end")
    unrelated = contract("CCC_01_01_2000-X", words("c"))
    groups = group_related([a, same_filer, near_copy, unrelated])
    assert sorted(len(g) for g in groups) == [1, 3]


def test_frozen_splits_have_the_right_size_and_do_not_overlap():
    dev, test = load_split("dev"), load_split("test")
    assert (len(set(dev)), len(set(test))) == (50, 100)
    assert not set(dev) & set(test)


@pytest.mark.data
@pytest.mark.skipif(not CUAD.exists(), reason="CUAD not downloaded")
def test_frozen_splits_can_be_reproduced_and_hold_one_contract_per_group():
    groups = group_related(load_contracts())
    dev, test = load_split("dev"), load_split("test")
    assert choose(groups) == (dev, test)
    chosen = set(dev) | set(test)
    assert all(sum(c.id in chosen for c in group) <= 1 for group in groups)
