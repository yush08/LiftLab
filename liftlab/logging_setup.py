"""Structured (JSON-lines) logging for the pipeline and API.

One line per event: machine-greppable, aggregatable, and safe to ship to any log
drain. Call setup_logging() once at a process entry point; everywhere else call
get_logger(__name__-ish) and event()/timed().

SAFETY: only names, counts, durations and status strings are ever logged here.
Never pass credentials, tokens, raw customer rows or personal data to these
helpers — log aggregates (counts, rates), not records.
"""
from __future__ import annotations

import json
import logging
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT_LOGGER = "liftlab"
_configured = False


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created))
            + f".{int(record.msecs):03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        fields = getattr(record, "extra_fields", None)
        if fields:
            payload.update(fields)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info).splitlines()[-1]
        return json.dumps(payload, default=str)


def setup_logging(level: int = logging.INFO, logfile: str | Path | None = None) -> logging.Logger:
    """Configure the 'liftlab' logger once. Idempotent."""
    global _configured
    root = logging.getLogger(ROOT_LOGGER)
    if _configured:
        return root
    root.setLevel(level)
    root.propagate = False
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(JsonFormatter())
    root.addHandler(sh)
    if logfile:
        p = Path(logfile)
        p.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(p, encoding="utf-8")
        fh.setFormatter(JsonFormatter())
        root.addHandler(fh)
    _configured = True
    return root


def get_logger(name: str) -> logging.Logger:
    """A child of the 'liftlab' logger. setup_logging() need not have run yet."""
    return logging.getLogger(f"{ROOT_LOGGER}.{name}")


def event(logger: logging.Logger, msg: str, level: int = logging.INFO, **fields) -> None:
    """Emit one structured event. Extra keyword fields become top-level JSON keys."""
    logger.log(level, msg, extra={"extra_fields": fields})


@contextmanager
def timed(logger: logging.Logger, msg: str, **fields):
    """Log start/end of a block with a measured duration_ms. Re-raises on error,
    logging a failed event with the duration first."""
    t0 = time.perf_counter()
    event(logger, f"{msg} started", **fields)
    try:
        yield
    except Exception as e:  # noqa: BLE001 - we re-raise after logging
        dt = round((time.perf_counter() - t0) * 1000, 1)
        event(logger, f"{msg} failed", level=logging.ERROR, duration_ms=dt,
              error=type(e).__name__, **fields)
        raise
    else:
        dt = round((time.perf_counter() - t0) * 1000, 1)
        event(logger, f"{msg} done", duration_ms=dt, **fields)
