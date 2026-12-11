"""Download the PSPLIB single-mode sets used in T2 and build the reference-value table.

Downloads the j30/j60/j120 archives and solution files into the git-ignored ``data/raw``
folder, copies only the instances required by the assignment into ``instancias/`` and writes
``instancias/best_known.csv`` with the reference makespan of each instance.

Reference value:
* j30  -> proven optimum (j30opt.sm).
* j60/j120 -> best known upper bound (``*hrs.sm``); it is flagged as optimal when it matches
  the best known lower bound (``*lb.sm``).

Usage: ``uv run python scripts/download_instances.py``
"""

from __future__ import annotations

import csv
import re
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "instancias"
BASE_URL = "https://www.om-db.wi.tum.de/psplib"

# (set name, parameter groups, instances per group) as required by the assignment
# j30: j301_1..j303_6 (26) | j60: j601_1..j603_6 (26) | j120: j1201_1..j1201_3 (3)
SELECTION = {
    "j30": [(1, range(1, 11)), (2, range(1, 11)), (3, range(1, 7))],
    "j60": [(1, range(1, 11)), (2, range(1, 11)), (3, range(1, 7))],
    "j120": [(1, range(1, 4))],
}


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1000:
        return
    print(f"downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "python-urllib"})
    with urllib.request.urlopen(req) as resp, open(dest, "wb") as fh:
        shutil.copyfileobj(resp, fh)


def parse_table(path: Path) -> dict[tuple[int, int], int]:
    """Parse lines of the form ``par inst value ...`` from PSPLIB solution files."""
    values: dict[tuple[int, int], int] = {}
    pattern = re.compile(r"^\s*(\d+)\s+(\d+)\s+(\d+)\b")
    for line in path.read_text(errors="ignore").splitlines():
        m = pattern.match(line)
        if m:
            par, inst, val = map(int, m.groups())
            values[(par, inst)] = val
    return values


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    for s in SELECTION:
        zpath = RAW / f"{s}.sm.zip"
        download(f"{BASE_URL}/download_dataset.php?set={s}&mode=sm&format=zip", zpath)
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(RAW / s)
        download(f"{BASE_URL}/download_solution.php?set={s}&mode=sm&type=hrs", RAW / f"{s}hrs.sm")
    download(f"{BASE_URL}/download_solution.php?set=j30&mode=sm&type=opt", RAW / "j30opt.sm")
    for s in ("j60", "j120"):
        download(f"{BASE_URL}/download_solution.php?set={s}&mode=sm&type=lb", RAW / f"{s}lb.sm")

    rows = []
    for s, groups in SELECTION.items():
        if s == "j30":
            ub = parse_table(RAW / "j30opt.sm")
            lb = ub
        else:
            ub = parse_table(RAW / f"{s}hrs.sm")
            lb = parse_table(RAW / f"{s}lb.sm")
        (OUT / s).mkdir(exist_ok=True)
        for par, insts in groups:
            for inst in insts:
                name = f"{s}{par}_{inst}"
                src = next((RAW / s).rglob(f"{name}.sm"))
                shutil.copy(src, OUT / s / f"{name}.sm")
                rows.append(
                    {
                        "instance": name,
                        "set": s,
                        "best_known": ub[(par, inst)],
                        "lower_bound": lb[(par, inst)],
                        "is_optimal": int(ub[(par, inst)] == lb[(par, inst)]),
                    }
                )

    with open(OUT / "best_known.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} instances written to {OUT}")


if __name__ == "__main__":
    main()
