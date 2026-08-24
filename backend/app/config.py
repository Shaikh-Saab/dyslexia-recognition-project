from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven configuration. See backend/.env.example for all fields."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    # Matches http(s)://<private-lan-ip>:5173 so the frontend can be reached from a
    # phone on the same Wi-Fi (e.g. scanning the dev-server QR code) without
    # needing to hardcode a specific DHCP-assigned IP. https because the dev
    # server serves HTTPS (required for camera access on the phone); the
    # default flow proxies API calls same-origin and doesn't need CORS at all,
    # but this still covers anyone who sets VITE_API_BASE_URL explicitly.
    cors_origin_regex: str = (
        r"https?://(192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):5173"
    )

    cnn_model_path: str = ""
    nlp_model_name: str = "distilbert-base-uncased"

    max_upload_size_mb: int = 10
    retain_uploads: bool = False

    dataset_config_path: str = "../configs/dataset_config.yaml"
    model_config_path: str = "../configs/model_config.yaml"

    # Phase 7: experimental LLM vision pathway. All default to a safe/disabled
    # state -- Settings() must never fail to construct just because no vision
    # provider is configured (get_vision_provider() is what raises, not this).
    vision_provider: str = "gemini"
    gemini_api_key: str = ""
    vision_model: str = "gemini-3.5-flash"
    vision_temperature: float = 0.2
    vision_request_timeout_seconds: int = 45

    # Provider-agnostic setting for POST /assess/vision. Deliberately a
    # DIFFERENT setting from vision_provider above (which backs the
    # Phase 7 /assess/handwriting-llm endpoint only) -- reusing that name
    # here would let setting it to "cnn" silently change /assess/handwriting-llm's
    # behavior too. Defaults to "gemini" (frozen Prompt B): the CNN was shown,
    # across three independent realistic-photo evaluations
    # (results/phase6_domain_adaptation/, results/phase8_gemini_generalization/,
    # results/deployment_domain_evaluation/), to collapse into a near-constant-
    # positive classifier on real phone photos, while Gemini/Prompt B did not.
    # This is deployment-domain evidence only, not clinical validation -- see
    # results/deployment_domain_evaluation/DEPLOYMENT_CHANGE_REPORT.md. The CNN
    # remains fully trained and available as the documented baseline/fallback
    # via unified_vision_provider=cnn; /assess/handwriting (the separate,
    # hardwired-CNN production endpoint) is entirely unaffected either way.
    unified_vision_provider: str = "gemini"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
