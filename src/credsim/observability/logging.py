"""structlog configuration (docs/intent.md section 8): JSON lines to a file, with bound context.

``run_id``, ``item_id`` and ``analyst`` are bound with ``structlog.contextvars`` where they become
known, so no function passes them around. Nothing here logs a secret or a prompt body.

Loggers are fetched where they are used (``structlog.get_logger()`` in the function), never at import
time or cached, so ``structlog.testing.capture_logs`` sees every event.
"""

from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import structlog
from structlog.contextvars import merge_contextvars


@contextmanager
def logging_to(log_file: Path, level: int = logging.INFO) -> Generator[None]:
    """Write JSON log lines to ``log_file`` (appending) for the length of the ``with`` block."""
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8", newline="\n") as handle:
        structlog.configure(
            processors=[
                merge_contextvars,
                structlog.processors.add_log_level,
                structlog.processors.TimeStamper(fmt="iso", utc=True),
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(ensure_ascii=False),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(level),
            logger_factory=structlog.WriteLoggerFactory(file=handle),
            cache_logger_on_first_use=False,
        )
        try:
            yield
        finally:
            structlog.reset_defaults()
