import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

# Load configuration from pybackend/.env, backend/.env, or project root .env if available
for _env_file in (BASE_DIR / ".env", PROJECT_DIR / "backend" / ".env", PROJECT_DIR / ".env"):
    if _env_file.is_file():
        load_dotenv(_env_file)


class Settings(BaseSettings):
    APP_NAME: str = "Vyapar Sarthi Sangi"
    APP_VERSION: str = "1.0.0"

    # Database: MongoDB Atlas is the unified cloud database across Node & Python
    MONGODB_URI: str = os.getenv("MongDB", os.getenv("MONGODB_URI", ""))
    MONGODB_DB_NAME: str = os.getenv("DB_NAME", "test")

    # Storage
    STORAGE_DIR: Path = PROJECT_DIR / "storage"

    # Upload limits (10 GB = 10240 MB)
    MAX_UPLOAD_SIZE_MB: int = 10240

    # Node.js auth service integration
    NODE_BACKEND_URL: str = "http://localhost:3000"

    # Frontend origins
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "https://vyapar-sarthi-sangi.onrender.com"
    ]

    # AI provider keys & OpenRouter configuration
    OPENROUTER_API_KEY: str | None = os.getenv("OPENROUTER_API_KEY", "")
    OPENROUTER_BASE_URL: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    VSS_CENTRAL_MODEL: str = os.getenv("VSS_CENTRAL_MODEL", os.getenv("VSS_PRIMARY_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"))
    VSS_FAST_MODEL: str = os.getenv("VSS_FAST_MODEL", "google/gemma-4-26b-a4b-it:free")
    VSS_REASONING_MODEL: str = os.getenv("VSS_REASONING_MODEL", "google/gemma-4-31b-it:free")
    VSS_MULTIMODAL_MODEL: str = os.getenv("VSS_MULTIMODAL_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free")
    OPENAI_API_KEY: str | None = None
    JWT_SECRET: str = os.getenv("JWT_SECRET", "vss_ai_production_jwt_secret_key")

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )


settings = Settings()

# Ensure all storage directories exist
for folder in ["uploads", "processed", "reports", "models"]:
    (settings.STORAGE_DIR / folder).mkdir(parents=True, exist_ok=True)
