"""Logging configuration for the pipeline."""

import logging
import sys


def setup_logging(level: int = logging.INFO) -> None:
    """Configure logging with a consistent format.

    Args:
        level: The logging level (default: INFO).
    """
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
