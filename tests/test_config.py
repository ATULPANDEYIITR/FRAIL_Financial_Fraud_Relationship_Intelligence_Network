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



def test_production_requires_named_users_and_postgresql():
    settings = Settings(
        app_env="production",
        database_path="data/frail.sqlite3",
        demo_seed=False,
        api_key="legacy-shared-api-key-that-is-long-enough",
    )
    with pytest.raises(RuntimeError, match="AUTH_ENABLED=true and PostgreSQL"):
        settings.validate()


def test_production_named_user_mode_accepts_postgresql_without_shared_api_key():
    settings = Settings(
        app_env="production",
        database_path="data/frail.sqlite3",
        demo_seed=False,
        auth_enabled=True,
        database_url="postgresql://frail:secret@localhost:5432/frail",
    )
    settings.validate()


def test_authentication_requires_postgresql_database_url():
    settings = Settings(app_env="test", auth_enabled=True, database_url="sqlite:///tmp/frail.db")
    with pytest.raises(RuntimeError, match="must use PostgreSQL"):
        settings.validate()


def test_named_user_authentication_rejects_wildcard_cors_origins():
    settings = Settings(
        app_env="test",
        auth_enabled=True,
        database_url="postgresql://frail:secret@localhost:5432/frail",
        cors_origins=("*",),
        demo_seed=False,
    )
    with pytest.raises(RuntimeError, match="must not include"):
        settings.validate()
