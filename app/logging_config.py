"""Logging configuration."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path


def setup_logging(debug: bool = False) -> None:
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)

    level = logging.DEBUG if debug else logging.INFO
    fmt = "%(asctime)s %(levelname)-8s %(name)s - %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    # Rotating file handler — 5 MB × 5 files
    file_handler = logging.handlers.RotatingFileHandler(
        logs_dir / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(fmt, datefmt=datefmt))

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(logging.Formatter(fmt, datefmt=datefmt))

    logging.basicConfig(
        level=level,
        handlers=[file_handler, stream_handler],
    )

    # Quieten noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("googleapiclient").setLevel(logging.WARNING)
