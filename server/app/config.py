"""Load backend settings explicitly, without reading credentials at import time."""

from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / '.env'


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding='utf-8',
        hide_input_in_errors=True,
    )

    gemini_api_key: SecretStr
    firecrawl_api_key: SecretStr
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = 'ai-travel-planner'
    gemini_model: str = Field(default='gemini-3.5-flash-lite', pattern=r'^[\w.-]+$')
    research_rounds: int = Field(default=3, ge=1, le=5)
    results_per_search: int = Field(default=3, ge=1, le=8)
    review_rounds: int = Field(default=2, ge=0, le=4)

    @classmethod
    def load(cls, *, env_file: Path | None = ENV_FILE, **overrides: object) -> Self:
        """Load environment-backed fields and validate explicit overrides."""
        return cls.model_validate({'_env_file': env_file, **overrides})

    @field_validator('gemini_api_key', 'firecrawl_api_key', 'langsmith_api_key')
    @classmethod
    def reject_blank_key(cls, key: SecretStr | None) -> SecretStr | None:
        if key is not None and not key.get_secret_value().strip():
            raise ValueError('API key cannot be blank')
        return key

    @model_validator(mode='after')
    def require_tracing_key(self) -> Self:
        if self.langsmith_tracing and self.langsmith_api_key is None:
            raise ValueError('Set LANGSMITH_API_KEY to enable tracing')
        return self
