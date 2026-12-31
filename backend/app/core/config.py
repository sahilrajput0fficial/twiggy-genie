from typing import Literal, List

from pydantic import model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = ""
    redis_url: str = ""
    cache_ttl_seconds: int = 60
    secret_key: str = ""
    environment: Literal["dev", "prod"] = "prod"
    seed_on_startup: bool | None = None
    allowed_origins: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:8000",
    ]

    mcp_server_url: str = "http://localhost:8000/mcp/"
    llm_provider: Literal["groq", "openrouter"] = "groq"
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    embedding_api_key: str = ""
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1024
    embedding_cache_ttl_seconds: int = 86400
    llm_model: str = "llama-3.3-70b-versatile"
    summary_model : str = "openai/gpt-4o-mini"

    model_config = {
        "env_file": ".env",
        "extra": "ignore",
    }

    @model_validator(mode="after")
    def _default_seed_on_startup(self) -> "Settings":
        if self.seed_on_startup is None:
            self.seed_on_startup = self.environment == "dev"
        return self


settings = Settings()
