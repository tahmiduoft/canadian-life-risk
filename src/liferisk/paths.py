from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw"
LOCAL = ROOT / "data/local"
DB = LOCAL / "workbench.sqlite"
OUTPUT = ROOT / "outputs/full"
