from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434")
    ollama_embed_model: str = Field(default="nomic-embed-text")
    ollama_llm_model: str = Field(default="qwen2.5-coder:14b")

    # Neo4j
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(default="graphrag_password")

    # ChromaDB
    chroma_persist_dir: str = Field(default="./data/chroma_db")

    # Indexing
    codebase_root: str = Field(default="./data/codebases")

    # Embeddings: ollama | graphcodebert
    embed_provider: str = Field(default="ollama")

    # Reranker
    enable_reranker: bool = Field(default=False)

    # API
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    # Chainlit UI
    chainlit_host: str = Field(default="0.0.0.0")
    chainlit_port: int = Field(default=8001)

    # Logging
    log_level: str = Field(default="INFO")

    # Performance tuning
    embed_batch_size: int = Field(default=32)
    embed_concurrency: int = Field(default=4)
    neo4j_batch_size: int = Field(default=100)


settings = Settings()
