import logging
import re
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = ROOT_DIR / ".env"
_OPENROUTER_KEY_PATTERN = re.compile(r"^\s*OPENROUTER_API_KEY\s*=\s*(.*)$")

logger = logging.getLogger(__name__)


def _strip_env_value(raw: str) -> str:
    value = raw.strip()
    if value.startswith('"') and value.endswith('"'):
        return value[1:-1].strip()
    if value.startswith("'") and value.endswith("'"):
        return value[1:-1].strip()
    return value


def _read_openrouter_key_from_env_file() -> str | None:
    """Return the last OPENROUTER_API_KEY value from .env without logging it."""
    if not ENV_FILE.is_file():
        return None

    last_value: str | None = None
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        match = _OPENROUTER_KEY_PATTERN.match(line)
        if match is None or line.lstrip().startswith("#"):
            continue
        last_value = _strip_env_value(match.group(1))
    return last_value


def openrouter_key_config_hint() -> str:
    """Return a safe, user-facing hint when OpenRouter is not configured."""
    if settings.openrouter_api_key:
        return ""

    if not ENV_FILE.is_file():
        return (
            "OpenRouter API key not configured — copy .env.example to .env at the repo root "
            "(same folder as init.sh) and set OPENROUTER_API_KEY"
        )

    env_file_value = _read_openrouter_key_from_env_file()
    if env_file_value is None:
        return (
            "OpenRouter API key not configured — add OPENROUTER_API_KEY=your-key to .env at the "
            "repo root (same folder as init.sh)"
        )
    if not env_file_value:
        return (
            "OpenRouter API key not configured — OPENROUTER_API_KEY is present in .env but empty; "
            "paste your key after the =, save the file, and restart the backend"
        )

    return (
        "OpenRouter API key not configured — OPENROUTER_API_KEY is set in .env but failed to load; "
        "remove surrounding quotes/spaces and restart the backend"
    )


# Explicit load so repo-root .env is picked up regardless of process cwd
# (uvicorn runs from backend/). override=True ensures .env wins over empty shell exports.
if ENV_FILE.is_file():
    load_dotenv(ENV_FILE, override=True)
else:
    logger.warning(
        "No .env at %s — copy .env.example to .env and set OPENROUTER_API_KEY (optional)",
        ENV_FILE,
    )


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    upload_dir: Path = Field(default=ROOT_DIR / "data" / "uploads", validation_alias="UPLOAD_DIR")
    openrouter_api_key: str | None = Field(default=None, validation_alias="OPENROUTER_API_KEY")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        validation_alias="OPENROUTER_BASE_URL",
    )
    openrouter_vision_model: str = Field(
        default="google/gemini-2.0-flash-001",
        validation_alias="OPENROUTER_VISION_MODEL",
    )
    openrouter_image_model: str = Field(
        default="google/gemini-2.5-flash-image",
        validation_alias="OPENROUTER_IMAGE_MODEL",
    )
    # Seedream 4.5 when bride/groom headshots are included — better identity than Gemini flash/pro.
    openrouter_subject_image_model: str = Field(
        default="bytedance-seed/seedream-4.5",
        validation_alias="OPENROUTER_SUBJECT_IMAGE_MODEL",
    )
    seed_example_board: bool = Field(default=True, validation_alias="SEED_EXAMPLE_BOARD")
    vibe_tag_timeout_seconds: float = 10.0
    image_synthesis_timeout_seconds: float = 30.0
    image_synthesis_max_references: int = Field(default=5, ge=1, le=10)
    # Cap mood-board refs when couple headshots are present so identity refs are not diluted.
    image_synthesis_max_inspiration_with_subjects: int = Field(default=2, ge=0, le=8)
    image_synthesis_max_image_dimension: int = Field(default=512, ge=128, le=2048)
    image_synthesis_subject_max_image_dimension: int = Field(default=1536, ge=256, le=2048)

    @field_validator("openrouter_api_key", mode="before")
    @classmethod
    def normalize_openrouter_api_key(cls, value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @field_validator("upload_dir", mode="before")
    @classmethod
    def resolve_upload_dir(cls, value: object) -> Path:
        if value is None or value == "":
            return ROOT_DIR / "data" / "uploads"
        path = Path(str(value))
        if not path.is_absolute():
            path = ROOT_DIR / path
        return path


settings = Settings()

if settings.openrouter_api_key:
    logger.info("OpenRouter API key loaded")
else:
    logger.info("%s", openrouter_key_config_hint())
