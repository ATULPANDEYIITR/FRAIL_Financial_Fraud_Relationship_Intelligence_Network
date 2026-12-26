from __future__ import annotations

import pytest

from src.frail.config import Settings


def test_rate_limit_defaults_are_safe_for_the_single_instance_workspace():
    settings = Settings()

    assert settings.rate_limit_requests == 120
    assert settings.rate_limit_window_seconds == 60
    settings.validate()


@pytest.mark.parametrize(
    ("requests", "window", "message"),
    [
        (0, 60, "RATE_LIMIT_REQUESTS"),
        (100_001, 60, "RATE_LIMIT_REQUESTS"),
        (120, 0, "RATE_LIMIT_WINDOW_SECONDS"),
        (120, 3601, "RATE_LIMIT_WINDOW_SECONDS"),
    ],
)
def test_invalid_rate_limit_settings_fail_configuration(requests, window, message):
    settings = Settings(
        rate_limit_requests=requests,
        rate_limit_window_seconds=window,
    )

    with pytest.raises(RuntimeError, match=message):
        settings.validate()
