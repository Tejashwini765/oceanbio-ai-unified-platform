"""Structured logging configuration for FastAPI application."""

import logging
import sys


def setup_logger(name: str = "ocean_platform", level: int = logging.INFO) -> logging.Logger:
    """Configures and returns a standardized logger instance.

    Args:
        name: Name of the logger, typically __name__.
        level: Logging level (default: INFO).

    Returns:
        logging.Logger: Configured logger.
    """
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(level)
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False
    return logger
