import sys
from typing import Any

from loguru import logger as _logger

_configured = False


def _configure_once() -> None:
    global _configured
    if _configured:
        return
    try:
        _logger.remove(0)
    except ValueError:
        pass
    _logger.configure(extra={"name": "shiruvox"})
    _logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> <level>{level}</level> {extra[name]}: {message}",
    )
    _configured = True


def get_logger(name: str) -> Any:
    _configure_once()
    return _logger.bind(name=name)
