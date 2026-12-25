"""Download CUAD v1 from Zenodo, verify it and unpack it into data/raw/.

Run: uv run python -m evaluation.download
"""

import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path

URL = "https://zenodo.org/records/4595826/files/CUAD_v1.zip?download=1"
MD5 = "c38f490a984420b8a62600db401fafd5"  # published on the Zenodo record
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
CUAD = RAW / "CUAD_v1"


def md5(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "md5").hexdigest()


def main() -> None:
    archive = RAW / "CUAD_v1.zip"
    RAW.mkdir(parents=True, exist_ok=True)
    if not archive.exists():
        partial = archive.with_suffix(".part")
        with urllib.request.urlopen(URL) as response, partial.open("wb") as f:
            shutil.copyfileobj(response, f)
        partial.rename(archive)
    if md5(archive) != MD5:
        raise SystemExit(f"Checksum mismatch: delete {archive} and run this again.")
    if not CUAD.exists():
        with zipfile.ZipFile(archive) as z:
            z.extractall(RAW)
    print(f"CUAD v1 verified and ready in {CUAD}")


if __name__ == "__main__":
    main()
