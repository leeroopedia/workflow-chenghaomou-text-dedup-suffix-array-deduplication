#!/usr/bin/env python3
"""
Run the suffix array deduplication pipeline.

This is the main entry point for executing substring-level exact
deduplication using suffix arrays.

Usage:
    python scripts/run_deduplication.py --config config/suffix_array.toml
    python scripts/run_deduplication.py --help
"""

import argparse
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config.settings import load_config_from_toml
from src.pipeline.suffix_array_pipeline import run_pipeline
from src.utils.logging import setup_logging

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run suffix array deduplication to remove repeated substrings from a text corpus.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Run with default config
    python scripts/run_deduplication.py --config config/suffix_array.toml

    # Run with custom length threshold
    python scripts/run_deduplication.py --config config/suffix_array.toml

    # Run with verbose logging
    python scripts/run_deduplication.py --config config/suffix_array.toml --verbose
        """,
    )
    parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to the TOML configuration file",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug-level logging",
    )
    args = parser.parse_args()

    setup_logging(level=logging.DEBUG if args.verbose else logging.INFO)

    if not args.config.exists():
        logger.error("Configuration file not found: %s", args.config)
        sys.exit(1)

    logger.info("Loading configuration from %s", args.config)
    config = load_config_from_toml(args.config)

    logger.info("Starting suffix array deduplication pipeline")
    run_pipeline(config)
    logger.info("Pipeline completed successfully")


if __name__ == "__main__":
    main()
