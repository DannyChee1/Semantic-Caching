from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # OpenAI Configuration
    openai_api_key: str
    llm_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"

    # PostgreSQL Configuration
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "semantic_cache"
    postgres_user: str = "cacheuser"
    postgres_password: str

    # Qdrant Configuration
    qdrant_host: str = "localhost"
    qdrant_port: int = 6334  # gRPC port (6333 is REST)
    qdrant_collection_name: str = "query_embeddings"
    
    # Quantization Configuration
    enable_quantization: bool = True  # Enable scalar quantization (4x compression, ~1% accuracy loss)
    quantization_always_ram: bool = True  # Keep quantized vectors in RAM for faster search

    # Cache Configuration
    similarity_threshold: float = 0.85
    cache_ttl_seconds: int = 3600
    time_sensitive_ttl_seconds: int = 300
    max_cache_size: int = 10000
    cleanup_interval_seconds: int = 3600
    
    # Reranking Configuration (Two-stage retrieval)
    enable_reranking: bool = True  # Enable cross-encoder reranking for better precision
    rerank_top_k: int = 5  # Number of top candidates to rerank
    
    # Hybrid Matching Configuration (Vector + Lexical)
    enable_lexical_matching: bool = True  # Enable lexical matching for hybrid search
    lexical_threshold: float = 0.3  # Minimum lexical similarity (Jaccard) to apply bonus
    enable_abbreviation_matching: bool = True  # Enable abbreviation matching (AI ↔ artificial intelligence)

    # Application Configuration
    app_name: str = "Semantic Cache API"
    debug: bool = False

    @property
    def database_url(self) -> str:
        return f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"

    @property
    def qdrant_url(self) -> str:
        return f"http://{self.qdrant_host}:{self.qdrant_port}"

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
