"""
Hybrid Retrieval Engine
Combines: Vector Search + Keyword Search + Graph Traversal
"""
from typing import List, Dict, Any

import structlog

logger = structlog.get_logger()


class HybridRetriever:
    """Merges results from multiple retrieval strategies."""

    def retrieve(self, query: str, top_k: int = 5, query_embedding: List[float] = None,
                 source_filter: List[str] = None) -> List[Dict]:
        """Execute hybrid retrieval and rerank results."""
        results_map: Dict[str, Dict] = {}

        # 1. Vector retrieval
        if query_embedding:
            from database.vector_store.store import vector_store
            vs = vector_store()
            vec_results = vs.query_embeddings(query_embedding, top_k=top_k * 2, source_filter=source_filter)
            for r in vec_results:
                key = r.get("chunk_id", r.get("text", "")[:50])
                r["vector_score"] = r.get("score", 0)
                r["keyword_score"] = 0
                r["graph_score"] = 0
                results_map[key] = r
            logger.debug("Vector results", count=len(vec_results))

        # 2. Keyword retrieval
        from database.metadata_store.keyword_store import keyword_store
        ks = keyword_store()
        kw_results = ks.search(query, top_k=top_k * 2, source_filter=source_filter)
        for r in kw_results:
            key = r.get("chunk_id", r.get("text", "")[:50])
            if key in results_map:
                results_map[key]["keyword_score"] = r.get("score", 0)
            else:
                r["vector_score"] = 0
                r["keyword_score"] = r.get("score", 0)
                r["graph_score"] = 0
                results_map[key] = r
        logger.debug("Keyword results", count=len(kw_results))

        # 3. Graph retrieval — boost documents mentioning graph neighbors
        try:
            from knowledge_graph.graph_manager import graph_manager
            import asyncio
            # Extract first 3 words as entity candidates
            candidates = query.split()[:3]
            for candidate in candidates:
                neighbors = graph_manager.store.get_neighbors(candidate, depth=1)
                neighbor_names = {n["entity"].lower() for n in neighbors}
                for key, r in results_map.items():
                    text_lower = r.get("text", "").lower()
                    overlap = sum(1 for n in neighbor_names if n in text_lower)
                    r["graph_score"] = r.get("graph_score", 0) + overlap * 0.1
        except Exception:
            pass

        # 4. Rerank with weighted fusion
        ranked = self._rerank(list(results_map.values()))

        # 5. Cross-encoder reranking for top candidates
        if len(ranked) > 0:
            candidates = ranked[:min(len(ranked), top_k * 3)]
            ranked = self.cross_encoder_rerank(query, candidates, top_k=top_k)

        return ranked[:top_k]

    def _rerank(self, results: List[Dict]) -> List[Dict]:
        """Reciprocal Rank Fusion + weighted combination."""
        for r in results:
            vs = r.get("vector_score", 0)
            ks = r.get("keyword_score", 0)
            gs = r.get("graph_score", 0)
            # Normalize and weight
            r["final_score"] = 0.6 * vs + 0.3 * min(ks / 10, 1.0) + 0.1 * min(gs, 1.0)

        results.sort(key=lambda x: x["final_score"], reverse=True)

        # Deduplicate by text similarity (simple)
        seen_texts = set()
        deduped = []
        for r in results:
            text_key = r.get("text", "")[:100]
            if text_key not in seen_texts:
                seen_texts.add(text_key)
                deduped.append(r)

        return deduped

    def cross_encoder_rerank(self, query: str, results: List[Dict], top_k: int = 5) -> List[Dict]:
        """
        Cross-encoder reranking using sentence-transformers.
        Much more accurate than bi-encoder similarity for final ranking.
        Falls back gracefully if model not available.
        """
        if not results:
            return results
        try:
            from sentence_transformers import CrossEncoder
            model = self._get_cross_encoder()
            if model is None:
                return results[:top_k]
            pairs = [(query, r.get("text", "")[:512]) for r in results]
            scores = model.predict(pairs)
            for r, score in zip(results, scores):
                r["cross_encoder_score"] = float(score)
                r["final_score"] = 0.4 * r.get("final_score", 0) + 0.6 * float(score)
            results.sort(key=lambda x: x["final_score"], reverse=True)
            logger.debug("Cross-encoder reranking done", results=len(results))
        except Exception as e:
            logger.warning("Cross-encoder reranking failed, using base scores", error=str(e))
        return results[:top_k]

    def _get_cross_encoder(self):
        """Lazy-load cross-encoder model (cached)."""
        if not hasattr(self, "_cross_encoder_model"):
            try:
                from sentence_transformers import CrossEncoder
                self._cross_encoder_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
                logger.info("Cross-encoder model loaded")
            except Exception as e:
                logger.warning("Could not load cross-encoder", error=str(e))
                self._cross_encoder_model = None
        return self._cross_encoder_model


hybrid_retriever = HybridRetriever()
