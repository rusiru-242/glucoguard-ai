import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from shared.utilities.logging_setup import LEVEL_ENV_VAR, LOGGER_NAME, get_logger, setup_logging


@pytest.fixture(autouse=True)
def _reset_logger() -> Iterator[None]:
    yield
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


def test_default_level_info(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(LEVEL_ENV_VAR, raising=False)
    logger = setup_logging()
    assert logger.name == LOGGER_NAME
    assert logger.level == logging.INFO


def test_level_from_string_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    assert setup_logging("debug").level == logging.DEBUG
    monkeypatch.setenv(LEVEL_ENV_VAR, "WARNING")
    assert setup_logging().level == logging.WARNING


def test_invalid_level_raises() -> None:
    with pytest.raises(ValueError):
        setup_logging("LOUD")


def test_repeated_setup_does_not_duplicate_handlers() -> None:
    setup_logging()
    logger = setup_logging()
    assert len(logger.handlers) == 1


def test_log_file_written(tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "run.log"
    setup_logging("INFO", log_file=log_file)
    get_logger("test").info("hello file")
    for handler in logging.getLogger(LOGGER_NAME).handlers:
        handler.flush()
    content = log_file.read_text(encoding="utf-8")
    assert "hello file" in content
    assert "glucoguard.test" in content


def test_get_logger_is_child() -> None:
    assert get_logger("modules.a").name == f"{LOGGER_NAME}.modules.a"
    assert get_logger().name == LOGGER_NAME
    assert get_logger("modules.a").parent is not None
