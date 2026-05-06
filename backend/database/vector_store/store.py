"""
Vector store — FAISS local (default) with optional Pinecone.
Handles storage and retrieval of document embeddings.
"""
import json
import os
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import numpy as np
import structlog

logger = structlog.get_logger()

STORE_PATH = Path.home() / '.goat_rag' / 'faiss'
STORE_PATH.mkdir(parents=True, exist_ok=True)


class LocalVectorStore:
    """FAISS-based local vector store."""

    def __init__(self):
        self.index = None
        self.metadata: List[Dict] = []
        self.dimension: Optional[int] = None
        self._load()

    def _load(self):
        idx_path = STORE_PATH / "index.pkl"
        meta_path = STORE_PATH / "metadata.json"
        if idx_path.exists() and meta_path.exists():
            try:
                import faiss
                with open(idx_path, "rb") as f:
                    self.index = pickle.load(f)
                with open(meta_path) as f:
                    self.metadata = json.load(f)
                if self.index is not None and self.index.ntotal > 0:
                    self.dimension = self.index.d
                logger.info("Vector store loaded", vectors=len(self.metadata))
            except Exception as e:
                logger.warning("Could not load vector store", error=str(e))

    def _save(self):
        import faiss, pickle
        with open(STORE_PATH / "index.pkl", "wb") as f:
            pickle.dump(self.index, f)
        with open(STORE_PATH / "metadata.json", "w") as f:
            json.dump(self.metadata, f)

    def store_embeddings(self, embeddings: List[List[float]], metadata_list: List[Dict]) -> bool:
        import faiss
        arr = np.array(embeddings, dtype=np.float32)
        if self.index is None:
            self.dimension = arr.shape[1]
            self.index = faiss.IndexFlatIP(self.dimension)  # Inner product (cosine for normalized)
        self.index.add(arr)
        self.metadata.extend(metadata_list)
        self._save()
        logger.info("Stored embeddings", count=len(embeddings), total=len(self.metadata))
        return True

    def query_embeddings(self, query_embedding: List[float], top_k: int = 5,
                          source_filter: Optional[List[str]] = None) -> List[Dict]:
        if self.index is None or self.index.ntotal == 0:
            return []
        arr = np.array([query_embedding], dtype=np.float32)
        # Fetch extra candidates when filtering so we still return top_k after filter
        fetch_k = min(self.index.ntotal, top_k * 10 if source_filter else top_k)
        scores, indices = self.index.search(arr, fetch_k)
        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < len(self.metadata):
                result = dict(self.metadata[idx])
                result["score"] = float(score)
                if source_filter:
                    src = result.get("source", "")
                    doc_id = result.get("document_id", "")
                    if not any(f in src or f in doc_id for f in source_filter):
                        continue
                results.append(result)
                if len(results) >= top_k:
                    break
        return results

    def _rebuild_index(self, keep_indices: List[int]):
        """Rebuild FAISS index keeping only specified metadata indices."""
        import faiss
        if not keep_indices or self.index is None:
            self.index = faiss.IndexFlatIP(self.dimension or 384)
            self.metadata = []
            self._save()
            return
        # Reconstruct vectors for kept indices
        vectors = np.array([self.index.reconstruct(int(i)) for i in keep_indices], dtype=np.float32)
        self.metadata = [self.metadata[i] for i in keep_indices]
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)
        self._save()

    def delete_embeddings(self, doc_id: str) -> bool:
        keep = [i for i, m in enumerate(self.metadata) if m.get("document_id") != doc_id]
        if len(keep) < len(self.metadata):
            self._rebuild_index(keep)
            logger.info("Vector store deleted doc", doc_id=doc_id[:8])
        return True

    def purge_stale(self, valid_doc_ids: set) -> int:
        keep = [i for i, m in enumerate(self.metadata) if m.get("document_id") in valid_doc_ids]
        removed = len(self.metadata) - len(keep)
        if removed > 0:
            self._rebuild_index(keep)
            logger.info("Vector store purged stale", removed=removed)
        return removed


class PineconeVectorStore:
    """Pinecone cloud vector store."""

    def __init__(self):
        from utils.config import settings
        import pinecone
        pinecone.init(api_key=settings.PINECONE_API_KEY, environment=settings.PINECONE_ENVIRONMENT)
        if settings.PINECONE_INDEX_NAME not in pinecone.list_indexes():
            pinecone.create_index(settings.PINECONE_INDEX_NAME, dimension=384)
        self.index = pinecone.Index(settings.PINECONE_INDEX_NAME)

    def store_embeddings(self, embeddings: List[List[float]], metadata_list: List[Dict]) -> bool:
        vectors = [(m["chunk_id"], emb, m) for emb, m in zip(embeddings, metadata_list)]
        self.index.upsert(vectors=vectors)
        return True

    def query_embeddings(self, query_embedding: List[float], top_k: int = 5) -> List[Dict]:
        result = self.index.query(vector=query_embedding, top_k=top_k, include_metadata=True)
        return [{"score": m.score, **m.metadata} for m in result.matches]

    def delete_embeddings(self, doc_id: str) -> bool:
        self.index.delete(filter={"document_id": doc_id})
        return True


def get_vector_store():
    """Factory — returns Pinecone if configured, else FAISS."""
    from utils.config import settings
    if settings.PINECONE_API_KEY:
        try:
            logger.info("Using Pinecone vector store")
            return PineconeVectorStore()
        except Exception as e:
            logger.warning("Pinecone failed, falling back to FAISS", error=str(e))
    logger.info("Using local FAISS vector store")
    return LocalVectorStore()


# Singleton
_store = None


def vector_store():
    global _store
    if _store is None:
        _store = get_vector_store()
    return _store
