"""Log to the console and to a file that is kept when the database is down."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def set_up_logging(level: str, data_dir: Path) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    problem = None
    try:
        folder = data_dir / "logs"
        folder.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(folder / "blink.log", maxBytes=2_000_000, backupCount=3)
        )
    except OSError as err:
        problem = err
    logging.basicConfig(
        level=level.upper(),
        handlers=handlers,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    # httpx and similar libraries log every request at INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if problem:
        logging.getLogger("blink").warning("Can't write the log file: %s", problem)
