import time
import pytest


@pytest.fixture(autouse=True)
def rate_limit_guard():
    """Small delay between integration tests to avoid HF free-tier rate limits."""
    yield
    time.sleep(3.5)
