"""Application configuration for the Raksha local privacy backend."""

from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings for Raksha FastAPI backend."""

    app_name: str = "Raksha Privacy Shield API"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    # Network & security
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_origins: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]
    allow_extension_origins: bool = True
    # Optional shared local secret if configured by user/extension
    local_api_token: str = ""

    # File & processing limits
    max_image_size_bytes: int = 15 * 1024 * 1024  # 15 MB
    max_text_length: int = 100_000
    supported_image_mimes: List[str] = [
        "image/png",
        "image/jpeg",
        "image/webp",
    ]

    # Model paths
    model_dir: Path = BASE_DIR / "backend" / "models" / "raksha-bert-pii"
    sensitivity_model_dir: Path = BASE_DIR / "backend" / "models" / "raksha-sensitivity-distilbert"
    stats_file: Path = BASE_DIR / "backend" / "app" / "raksha_stats.json"

    # Inference settings
    bert_confidence_threshold: float = 0.55
    max_sequence_length: int = 256

    model_config = {
        "env_prefix": "RAKSHA_",
        "case_sensitive": False,
    }


settings = Settings()
