"""Application settings, read from environment variables.

The database credentials are the same POSTGRES_* variables used by the SCADA's
postgres service (shared database). Defaults match the fallbacks in compose.yaml.
"""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

logger = logging.getLogger("mes.config")

DEFAULT_TZ = "America/Bogota"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
        # Treat VAR= (empty, e.g. from `${VAR:-}` in compose) as "not set".
        env_ignore_empty=True,
    )

    # Shared PostgreSQL (same database as the SCADA).
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "apm"
    postgres_user: str = "apm"
    postgres_password: str = "apm"
    db_connect_retries: int = 30
    db_connect_delay_s: float = 2.0

    # Auth.
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    admin_email: str = "admin@hacienda.local"
    admin_password: str = ""
    admin_name: str = "Administrador"
    # Demo access: the login page shows one button per role (admin, operador,
    # calidad) that signs in without a password. Meant for the local demo; set
    # DEMO_ACCESS=false wherever the MES is reachable by other people.
    demo_access: bool = True

    # HTTP.
    cors_origins: str = "http://localhost:8080,http://127.0.0.1:8080,http://localhost:5173"

    # Local time zone used for day/shift windows, report grouping and CSV timestamps.
    app_tz: str = Field(default=DEFAULT_TZ, validation_alias=AliasChoices("APP_TZ", "TZ"))

    # Optional, read-only. The MVP never connects to MQTT nor publishes commands
    # (line control belongs to the SCADA); kept only for future live subscriptions.
    mqtt_url: str = ""

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password safely.
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def tz_name(self) -> str:
        try:
            ZoneInfo(self.app_tz)
            return self.app_tz
        except (ZoneInfoNotFoundError, ValueError):
            return DEFAULT_TZ

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.tz_name)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if not settings.jwt_secret:
        settings.jwt_secret = secrets.token_urlsafe(48)
        logger.warning(
            "JWT_SECRET no está definido: se generó un secreto aleatorio temporal. "
            "Los tokens emitidos se invalidarán al reiniciar el backend. "
            "Defina JWT_SECRET en .env para producción."
        )
    if settings.tz_name != settings.app_tz:
        logger.warning("Zona horaria '%s' no válida; se usa %s.", settings.app_tz, DEFAULT_TZ)
    return settings
