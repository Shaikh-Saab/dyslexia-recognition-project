from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven configuration. See backend/.env.example for all fields."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    cnn_model_path: str = ""
    nlp_model_name: str = "distilbert-base-uncased"

    max_upload_size_mb: int = 10
    retain_uploads: bool = False

    dataset_config_path: str = "../configs/dataset_config.yaml"
    model_config_path: str = "../configs/model_config.yaml"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
