from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    deployment: Literal["sandbox", "staging"] = "sandbox"
    postgres_password: SecretStr = Field(min_length=1)
    observation_keys: dict[str, SecretStr] = Field(default_factory=dict)
    sandbox_callback_secret: SecretStr | None = Field(default=None, min_length=32)
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=55432, ge=1, le=65535)
    postgres_user: str = "bimketha"
    postgres_db: str = "bimketha"
    browser_origin: str = "https://localhost:5173"
    sms_gateway: str | None = None
    sms_token: SecretStr | None = None
    smtp_host: str | None = None
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    mail_sender: str | None = None

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
