from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven configuration. See backend/.env.example for all fields."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Matches http://<private-lan-ip>:5173 so the frontend can be reached from a
    # phone on the same Wi-Fi (e.g. scanning the dev-server QR code) without
    # needing to hardcode a specific DHCP-assigned IP.
    cors_origin_regex: str = (
        r"http://(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):5173"
    )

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
