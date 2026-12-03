"""Read-only batch validation CLI backed by reusable batch_processing logic."""
from __future__ import annotations

import argparse
import logging

from batch_processing import prepare_batch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
LOGGER = logging.getLogger("batch_validation")


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only validation of one order batch pair.")
    parser.add_argument("--batch", default="2023_01", help="Batch suffix, e.g. 2023_01 or unknown")
    args = parser.parse_args()
    LOGGER.info("Read-only validation started for batch: %s", args.batch)
    result = prepare_batch(args.batch)
    for key, value in result.summary.items():
        LOGGER.info("%s: %s", key, value)
    LOGGER.info("Validation completed. No source files or SQL Server tables were changed.")


if __name__ == "__main__":
    main()
