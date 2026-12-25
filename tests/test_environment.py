"""Checks on the setup that the rest of the project relies on."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def is_ignored(path: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "--quiet", path], cwd=ROOT)
    assert result.returncode in (0, 1), "git check-ignore failed"
    return result.returncode == 0


def test_runs_on_python_311_in_a_virtual_environment():
    assert sys.version_info[:2] == (3, 11)
    assert sys.prefix != sys.base_prefix


@pytest.mark.parametrize(
    "path",
    [".env", ".env.local", "data/CUAD_v1.zip", "data/raw/contract.pdf", ".wsl/dip/ext4.vhdx"],
)
def test_secrets_data_and_caches_are_ignored(path):
    assert is_ignored(path)


@pytest.mark.parametrize("path", [".env.example", "uv.lock", "src/contract_pipeline/__init__.py"])
def test_project_files_are_not_ignored(path):
    assert not is_ignored(path)


@pytest.mark.gpu
def test_gpu_computes_the_same_result_as_the_cpu():
    torch = pytest.importorskip("torch", reason="needs the docling extra")
    # is_available() alone can be True while the build lacks kernels for a new GPU.
    assert torch.cuda.is_available()
    a = torch.rand(256, 256)
    b = torch.rand(256, 256)
    on_gpu = (a.cuda() @ b.cuda()).cpu()
    assert torch.allclose(on_gpu, a @ b, rtol=1e-3)
