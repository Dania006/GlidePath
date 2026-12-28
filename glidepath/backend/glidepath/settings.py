from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="GLIDEPATH_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://glidepath:glidepath@localhost:5432/glidepath"
    allowed_origins: list[str] = ["http://localhost:3000"]
    # Needed to record a review. Leave it empty to make the dashboard read-only.
    review_key: str = ""

    @property
    def sqlalchemy_url(self) -> str:
        # Hosting providers hand out postgres:// addresses, which pick the wrong driver.
        for prefix in ("postgres://", "postgresql://"):
            if self.database_url.startswith(prefix):
                return "postgresql+psycopg://" + self.database_url[len(prefix) :]
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
