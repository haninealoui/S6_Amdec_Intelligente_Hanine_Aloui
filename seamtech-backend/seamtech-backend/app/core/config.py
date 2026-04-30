from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # PostgreSQL
    postgres_host:     str   = "localhost"
    postgres_port:     int   = 5432
    postgres_db:       str   = "amdec_db"
    postgres_user:     str   = "postgres"
    postgres_password: str   = "haninealoui"
    database_url:      str   = ""

    # Ollama
    ollama_base_url:   str   = "http://localhost:11434"
    ollama_model:      str   = "llama3.2"
    ollama_embed_model:str   = "nomic-embed-text"

    # ChromaDB
    chroma_persist_dir:str   = "./chroma_db"

    # API
    api_host:          str   = "0.0.0.0"
    api_port:          int   = 8000
    cors_origins:      str   = "http://localhost:3000"

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    class Config:
        env_file = ".env"
        extra    = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
