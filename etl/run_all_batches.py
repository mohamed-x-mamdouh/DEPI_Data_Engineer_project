"""Run all matching monthly/unknown order batch pairs sequentially.

This runner delegates all validation, transformation, quarantine, SQL loading,
and batch-log handling to etl/load_fact.py. It does not modify source files.

Usage from the project root:
    python etl/run_all_batches.py --dry-run
    python etl/run_all_batches.py
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BATCH_DIR = PROJECT_ROOT / "data" / "raw" / "batches"
LOADER = PROJECT_ROOT / "etl" / "load_fact.py"
ORDER_PATTERN = re.compile(r"^orders_(\d{4}_\d{2}|unknown)\.json$")


def discover_batches() -> list[str]:
    if not BATCH_DIR.is_dir():
        raise FileNotFoundError(f"Batch directory not found: {BATCH_DIR}")
    if not LOADER.is_file():
        raise FileNotFoundError(f"Fact loader not found: {LOADER}")

    order_batches: set[str] = set()
    for path in BATCH_DIR.iterdir():
        match = ORDER_PATTERN.fullmatch(path.name)
        if match and path.is_file():
            order_batches.add(match.group(1))

    item_batches = {
        path.stem.removeprefix("order_items_")
        for path in BATCH_DIR.glob("order_items_*.csv")
        if path.is_file()
    }

    missing_items = sorted(order_batches - item_batches)
    missing_orders = sorted(item_batches - order_batches)
    if missing_items or missing_orders:
        raise ValueError(
            "Batch pairs are incomplete. "
            f"Missing order-items files for: {missing_items}; "
            f"missing orders files for: {missing_orders}"
        )

    # Sort month batches chronologically and process the unknown batch last.
    monthly = sorted(batch for batch in order_batches if batch != "unknown")
    batches = monthly + (["unknown"] if "unknown" in order_batches else [])

    if len(batches) != 47:
        raise ValueError(
            f"Expected 47 matching batch pairs (46 monthly + unknown); found {len(batches)}."
        )

    return batches


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run all 47 order/order-item batches sequentially."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List the batch execution order without running the loader.",
    )
    args = parser.parse_args()

    batches = discover_batches()
    print(f"Discovered {len(batches)} matching batch pairs.")
    print("Execution order:")
    for index, batch in enumerate(batches, start=1):
        print(f"  {index:02d}/47  {batch}")

    if args.dry_run:
        print("DRY RUN: no batches were executed and SQL Server was not changed.")
        return 0

    completed = 0
    for index, batch in enumerate(batches, start=1):
        print(f"\n{'=' * 18} [{index}/47] {batch} {'=' * 18}", flush=True)
        result = subprocess.run(
            [sys.executable, str(LOADER), "--batch", batch],
            cwd=PROJECT_ROOT,
            check=False,
        )
        if result.returncode != 0:
            print(
                f"STOPPED: batch {batch} failed with exit code {result.returncode}. "
                "Fix the error, then rerun this script; batches already marked Success "
                "will be skipped by load_fact.py.",
                file=sys.stderr,
                flush=True,
            )
            return result.returncode or 1
        completed += 1

    print(
        f"\nRunner finished: {completed}/{len(batches)} loader invocations returned successfully."
    )
    print(
        "Check etl.ETL_Batch_Log in SQL Server for the authoritative per-batch statuses "
        "and inserted/quarantined/skipped counts."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
