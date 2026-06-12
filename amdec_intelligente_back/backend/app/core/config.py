from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # PostgreSQL
    postgres_host:      str = "localhost"
    postgres_port:      int = 5432
    postgres_db:        str = "amdec_db"
    postgres_user:      str = "postgres"
    postgres_password:  str = "haninealoui"
    database_url:       str = ""

    # Ollama
    ollama_base_url:    str = "http://localhost:11434"
    ollama_model:       str = "llama3.2"
    ollama_embed_model: str = "nomic-embed-text"

    # ChromaDB
    chroma_persist_dir: str = "./chroma_db"

    # Upload
    upload_dir:         str = "./uploads"
    max_file_size_mb:   int = 50

    # API
    api_host:           str = "0.0.0.0"
    api_port:           int = 8000
    cors_origins:       str = "http://localhost:3000,http://127.0.0.1:3000"

    # Sécurité
    secret_key:         str = "seamtech-secret-changez-en-prod"

    # SMTP — Email (Gmail ou autre)
    smtp_host:          str = ""
    smtp_port:          int = 587
    smtp_user:          str = ""
    smtp_password:      str = ""
    smtp_from:          str = ""

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def smtp_configured(self) -> bool:
        """Retourne True uniquement si SMTP est correctement configuré."""
        return bool(
            self.smtp_host
            and self.smtp_user
            and self.smtp_password
        )

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()