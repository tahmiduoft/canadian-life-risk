# Local CIA inputs

For the full run, download the ZIP from the [official experience database](https://www.cia-ica.ca/publications/226068de/) using **Download publication**. Save the original archive in this directory as `experience.zip`. Download the [traditional CIA2014 workbook](https://www.cia-ica.ca/publications/rp222040t1e/) the same way and save it here as `cia2014.xlsx`. Keep both files in their original format.

From the repository root, run the following commands.

```bash
.venv/bin/python scripts/acquire.py
bash scripts/rebuild.sh full
```

The acquisition command downloads missing inputs from the same official links and verifies SHA-256 against the [manifest](../manifest.csv). Existing inputs are checked and kept read-only. Rebuild imports the archive into SQLite and runs pricing, valuation, modeling, risk and reporting. The repository ignores raw inputs other than this README. See the [data dictionary](../dictionary.md) for source usage and exclusions.
