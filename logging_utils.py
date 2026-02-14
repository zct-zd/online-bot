"""Shared logging helpers for CTA services."""
from __future__ import annotations

import logging
from pathlib import Path


LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"


def setup_service_logger(name: str, log_path: str, level: int = logging.INFO) -> logging.Logger:
    """Configure a logger that writes both to file and stdout.

    The helper mirrors the data_fetcher writer: it ensures parent directories exist,
    clears duplicated handlers across reruns, and returns the configured logger.
    """

    path = Path(log_path)
    if path.parent:
        path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.propagate = False

    formatter = logging.Formatter(LOG_FORMAT)

    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    # reset handlers to avoid duplicate logs when reloading modules
    logger.handlers.clear()
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)

    return logger
