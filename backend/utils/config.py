"""Application configuration using pydantic-settings."""
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Core
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000

    # LLM — Groq is the default (free, no credit card)
    GROQ_API_KEY: str = ""
    OPENAI_API_KEY: str = ""          # optional fallback
    LLM_MODEL: str = "llama-3.1-8b-instant" # Groq's fast free model
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # RAG
    MAX_CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    TOP_K_RETRIEVAL: int = 5

    # Pinecone (optional)
    PINECONE_API_KEY: Optional[str] = None
    PINECONE_ENVIRONMENT: str = "us-east-1"
    PINECONE_INDEX_NAME: str = "goat-rag"

    # Neo4j (optional)
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "goatrag123"

    # Elasticsearch (optional)
    ELASTICSEARCH_URL: str = "http://localhost:9200"

    # Research
    MAX_RESEARCH_DEPTH: int = 3
    MAX_WEB_SOURCES: int = 10

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
