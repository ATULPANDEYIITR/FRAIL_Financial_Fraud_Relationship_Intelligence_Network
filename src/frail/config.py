"""Runtime configuration for FRAIL."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    app_env: str = "development"
    database_path: str = "data/frail.sqlite3"
    demo_seed: bool = True
    api_key: str = ""
    cors_origins: tuple[str, ...] = ("http://127.0.0.1:8000", "http://localhost:8000")
    high_value_threshold: float = 25_000.0
    risk_alert_threshold: int = 40
    rate_limit_requests: int = 120
    rate_limit_window_seconds: int = 60
    auth_enabled: bool = False
    database_url: str = ""
    session_ttl_seconds: int = 28_800

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(
            origin.strip()
            for origin in os.getenv(
                "CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000"
            ).split(",")
            if origin.strip()
        )
        return cls(
            app_env=os.getenv("APP_ENV", "development").strip().lower(),
            database_path=os.getenv("DATABASE_PATH", "data/frail.sqlite3").strip(),
            demo_seed=os.getenv("DEMO_SEED", "true").strip().lower() in {"1", "true", "yes"},
            api_key=os.getenv("API_KEY", ""),
            cors_origins=origins,
            high_value_threshold=float(os.getenv("HIGH_VALUE_THRESHOLD", "25000")),
            risk_alert_threshold=int(os.getenv("RISK_ALERT_THRESHOLD", "40")),
            rate_limit_requests=int(os.getenv("RATE_LIMIT_REQUESTS", "120")),
            rate_limit_window_seconds=int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60")),
            auth_enabled=os.getenv("AUTH_ENABLED", "false").strip().lower() in {"1", "true", "yes"},
            database_url=os.getenv("DATABASE_URL", "").strip(),
            session_ttl_seconds=int(os.getenv("SESSION_TTL_SECONDS", "28800")),
        )

    def validate(self) -> None:
        if self.auth_enabled and not self.database_url:
            raise RuntimeError("DATABASE_URL must be configured when AUTH_ENABLED=true")
        if self.database_url and not self.auth_enabled:
            raise RuntimeError("AUTH_ENABLED=true is required when DATABASE_URL is configured")
        if self.auth_enabled and not self.database_url.startswith(("postgresql://", "postgres://")):
            raise RuntimeError("DATABASE_URL must use PostgreSQL")
        if self.auth_enabled and "*" in self.cors_origins:
            raise RuntimeError("CORS_ORIGINS must not include '*' when AUTH_ENABLED=true")
        if self.app_env == "production":
            if self.demo_seed:
                raise RuntimeError("DEMO_SEED must be false when APP_ENV=production")
            if not self.auth_enabled:
                if not self.api_key:
                    raise RuntimeError("API_KEY must be configured when APP_ENV=production")
                if len(self.api_key) < 32:
                    raise RuntimeError("API_KEY must contain at least 32 characters in production")
                raise RuntimeError("AUTH_ENABLED=true and PostgreSQL are required in production")
        if not 600 <= self.session_ttl_seconds <= 86_400:
            raise RuntimeError("SESSION_TTL_SECONDS must be between 600 and 86400")
        if self.risk_alert_threshold < 0 or self.risk_alert_threshold > 100:
            raise RuntimeError("RISK_ALERT_THRESHOLD must be between 0 and 100")
        if not math.isfinite(self.high_value_threshold) or self.high_value_threshold <= 0:
            raise RuntimeError("HIGH_VALUE_THRESHOLD must be a finite value greater than zero")
        if not 1 <= self.rate_limit_requests <= 100_000:
            raise RuntimeError("RATE_LIMIT_REQUESTS must be between 1 and 100000")
        if not 1 <= self.rate_limit_window_seconds <= 3600:
            raise RuntimeError("RATE_LIMIT_WINDOW_SECONDS must be between 1 and 3600")
