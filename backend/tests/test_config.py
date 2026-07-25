from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import ENV_FILE, ROOT_DIR, openrouter_key_config_hint


def test_root_dir_points_at_repo_root() -> None:
    assert (ROOT_DIR / "init.sh").is_file()
    assert (ROOT_DIR / "backend" / "app" / "config.py").is_file()


def test_env_file_is_repo_root_dotenv() -> None:
    assert ENV_FILE == ROOT_DIR / ".env"


def test_openrouter_key_loads_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=loaded-from-env-file\n", encoding="utf-8")

    load_dotenv(env_file, override=True)

    class _TestSettings(BaseSettings):
        model_config = SettingsConfigDict(env_file=str(env_file), extra="ignore")
        openrouter_api_key: str | None = Field(default=None, validation_alias="OPENROUTER_API_KEY")

    assert _TestSettings().openrouter_api_key == "loaded-from-env-file"


def test_openrouter_key_empty_string_normalizes_to_none(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=   \n", encoding="utf-8")

    load_dotenv(env_file, override=True)

    class _TestSettings(BaseSettings):
        model_config = SettingsConfigDict(env_file=str(env_file), extra="ignore")
        openrouter_api_key: str | None = Field(default=None, validation_alias="OPENROUTER_API_KEY")

        @field_validator("openrouter_api_key", mode="before")
        @classmethod
        def normalize_openrouter_api_key(cls, value: object) -> str | None:
            if value is None:
                return None
            text = str(value).strip()
            return text or None

    assert _TestSettings().openrouter_api_key is None


def test_openrouter_key_config_hint_for_empty_env_value(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=\n", encoding="utf-8")
    monkeypatch.setattr("app.config.ENV_FILE", env_file)
    monkeypatch.setattr("app.config.settings", type("S", (), {"openrouter_api_key": None})())

    hint = openrouter_key_config_hint()

    assert "empty" in hint
    assert "OPENROUTER_API_KEY" in hint
