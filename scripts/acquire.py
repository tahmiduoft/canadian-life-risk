"""Acquire the two pinned public downloads, preserving existing raw inputs."""

import csv, hashlib, shutil, tempfile, urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for row in csv.DictReader((root / "data/manifest.csv").open()):
    target = root / "data/raw" / row["file"]
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        candidate = target if target.exists() else Path(folder) / target.name
        if not candidate.exists():
            with (
                urllib.request.urlopen(row["download"], timeout=180) as response,
                candidate.open("wb") as output,
            ):
                shutil.copyfileobj(response, output)
        with candidate.open("rb") as f:
            checksum = hashlib.file_digest(f, "sha256").hexdigest()
        if checksum != row["sha256"]:
            raise SystemExit(f"Source changed: review {target.name} before importing.")
        if not target.exists():
            candidate.rename(target)
        target.chmod(0o444)
        print(target.name, checksum)
