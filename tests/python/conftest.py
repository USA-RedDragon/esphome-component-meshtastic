import importlib
import sys
from pathlib import Path

import pytest
from esphome.const import KEY_CORE, KEY_TARGET_FRAMEWORK, KEY_TARGET_PLATFORM
from esphome.core import CORE

COMPONENTS_DIR = Path(__file__).resolve().parents[2] / "components"


def pytest_configure(config):
    if str(COMPONENTS_DIR) not in sys.path:
        sys.path.insert(0, str(COMPONENTS_DIR))


@pytest.fixture(scope="session")
def meshtastic():
    return importlib.import_module("meshtastic")


@pytest.fixture
def set_platform():
    """Return a function that points ESPHome's CORE at a target platform and framework."""

    def _set(platform, framework):
        CORE.data[KEY_CORE] = {KEY_TARGET_PLATFORM: platform, KEY_TARGET_FRAMEWORK: framework}

    yield _set
    CORE.data.pop(KEY_CORE, None)


@pytest.fixture
def esp32(set_platform):
    set_platform("esp32", "esp-idf")


@pytest.fixture
def esp8266(set_platform):
    set_platform("esp8266", "arduino")


@pytest.fixture
def zephyr(set_platform):
    set_platform("nrf52", "zephyr")
