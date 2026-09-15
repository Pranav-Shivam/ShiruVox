import logging

from core.logging import get_logger


def test_get_logger_returns_named_logger():
    logger = get_logger("shiruvox.test")

    assert logger.name == "shiruvox.test"
    assert logger.level == logging.INFO


def test_get_logger_does_not_duplicate_handlers():
    logger_a = get_logger("shiruvox.dup")
    logger_b = get_logger("shiruvox.dup")

    assert len(logger_b.handlers) == 1
    assert logger_a is logger_b
