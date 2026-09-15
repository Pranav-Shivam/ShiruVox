from core.logging import get_logger
from core.logging.logger import _logger


def test_get_logger_emits_messages_tagged_with_name():
    captured = []
    sink_id = _logger.add(lambda message: captured.append(message.record), format="{message}")

    logger = get_logger("shiruvox.test")
    logger.info("hello")

    _logger.remove(sink_id)
    assert any(r["extra"].get("name") == "shiruvox.test" and r["message"] == "hello" for r in captured)


def test_get_logger_does_not_duplicate_output():
    captured = []
    sink_id = _logger.add(lambda message: captured.append(message.record), format="{message}")

    get_logger("a")
    get_logger("b")
    get_logger("c").info("once")

    _logger.remove(sink_id)
    matches = [r for r in captured if r["message"] == "once"]
    assert len(matches) == 1
