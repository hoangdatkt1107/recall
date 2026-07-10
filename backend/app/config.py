from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://skw:skw_dev_password@localhost:5432/skw"

    jwt_secret: str = "dev-access-secret"
    refresh_secret: str = "dev-refresh-secret"
    secrets_enc_key: str = "dev-encryption-secret"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # LLM: default to Gemini, user can override with their own key
    llm_provider: str = "gemini"  # gemini | ollama
    allow_ollama: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    gemini_openai_base_url: str = (
        "https://generativelanguage.googleapis.com/v1beta/openai"  
    )
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"  # embeddings
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"

    # Embeddings: 768-dim (Matryoshka). Keep one model across the whole index
    embedding_provider: str = "gemini"  # gemini | ollama
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 768

    # File storage
    storage_backend: str = "local"  # local | azure_blob  
    upload_dir: str = "./data/uploads"  # local backend only
    azure_blob_connection_string: str = ""
    azure_blob_container: str = "uploads"
    max_upload_mb: int = 25

    cors_origins: str = "http://localhost:3000"

    # RAG tuning
    chunk_size: int = 1000
    chunk_overlap: int = 150
    retrieval_top_k: int = 6  

    # Hybrid retrieval + rerank 
    retrieval_fetch_k: int = 40  
    rerank_candidates: int = 40  
    keyword_enabled: bool = True  

    # Rerank needs torch, so it's off in the cloud build (hybrid still works without it)
    rerank_enabled: bool = False
    rerank_warmup: bool = False
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_device: str = ""
    rerank_batch_size: int = 16

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
