"""
Embedding generation using SentenceTransformers.
Supports batch processing for large datasets.
"""
import asyncio
from typing import List, Optional
import numpy as np
import structlog

logger = structlog.get_logger()

_model = None


def _get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        from utils.config import settings
        logger.info("Loading embedding model...", model=settings.EMBEDDING_MODEL)
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
        logger.info("Embedding model loaded")
    return _model


def generate_embedding(text: str) -> List[float]:
    """Generate embedding for a single text."""
    model = _get_model()
    embedding = model.encode(text, convert_to_numpy=True, normalize_embeddings=True)
    return embedding.tolist()


def batch_generate_embeddings(texts: List[str], batch_size: int = 64) -> List[List[float]]:
    """Generate embeddings for multiple texts in batches."""
    model = _get_model()
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        embeddings = model.encode(
            batch,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 100,
        )
        all_embeddings.extend(embeddings.tolist())
        logger.debug("Batch embedded", batch=i // batch_size + 1, total=len(texts) // batch_size + 1)
    return all_embeddings


async def async_generate_embedding(text: str) -> List[float]:
    """Async wrapper for embedding generation."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, generate_embedding, text)


async def async_batch_embeddings(texts: List[str]) -> List[List[float]]:
    """Async wrapper for batch embedding."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, batch_generate_embeddings, texts)
