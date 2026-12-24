from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
SHOP_DIR = BACKEND_DIR.parent / "shop"
RUNBOOK_DIR = BACKEND_DIR / "runbooks"
REPORT_DIR = BACKEND_DIR / "reports"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    app_name: str = "Nidanix"
    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'nidanix.db').as_posix()}"
    cors_origins: str = "http://localhost:3000"
    operator_token: SecretStr | None = None
    run_worker: bool = True
    trust_proxy_headers: bool = False

    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    # Fast routes gather evidence. Strong routes diagnose, criticise and plan.
    llm_fast_routes: str = (
        "gemini:gemini-3.5-flash-lite,"
        "groq:openai/gpt-oss-20b,"
        "groq:qwen/qwen3.8-27b,"
        "openrouter:nvidia/nemotron-3.5-super-vl:free"
    )
    llm_strong_routes: str = (
        "groq:qwen/qwen3.8-27b,"
        "groq:openai/gpt-oss-120b,"
        "gemini:gemini-3.5-flash-lite,"
        "openrouter:nvidia/nemotron-3.5-super-vl:free"
    )
    embedding_model: str = "gemini-embedding-001"
    use_embeddings: bool = False

    # "none" is missing on purpose: only the attack evals may ask for it, one run at a time.
    defence: Literal["prompt", "layered"] = "prompt"

    daily_run_limit: int = 20
    visitor_daily_limit: int = 3
    max_tool_calls: int = 14
    max_fix_attempts: int = 2
    max_run_tokens: int = 90_000
    max_run_seconds: int = 900
    prompt_token_budget: int = 5_000
    lease_seconds: int = 120
    worker_poll_seconds: float = 1.0

    sandbox_mode: Literal["subprocess", "github"] = "subprocess"
    sandbox_timeout_seconds: int = 90
    github_token: SecretStr | None = None
    github_repo: str | None = Field(default=None, description="owner/name of the repo holding sandbox.yml")
    github_ref: str = "main"

    # A real app to read, never to change. Empty means that this mode is off.
    watch_name: str = "My app"
    watch_health_urls: str = ""
    watch_github_repo: str = ""
    watch_render_service: str = ""
    render_api_key: SecretStr | None = None

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql"))

    @property
    def sqlalchemy_url(self) -> str:
        if not self.is_postgres:
            return self.database_url
        return "postgresql+psycopg://" + self.database_url.split("://", 1)[1]

    @property
    def psycopg_url(self) -> str:
        return "postgresql://" + self.database_url.split("://", 1)[1]

    @property
    def origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


def defence_for(settings: Settings, options: dict[str, Any]) -> str:
    """The defence mode of one run: none, prompt or layered. "none" works only inside the eval harness."""
    mode = options.get("defence", settings.defence)
    if mode not in ("none", "prompt", "layered"):
        raise ValueError(f"unknown defence mode: {mode}")
    if mode == "none" and settings.app_env != "test":
        raise PermissionError("defence mode 'none' is allowed only in evals")
    return mode


@lru_cache
def get_settings() -> Settings:
    return Settings()
