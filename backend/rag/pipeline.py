"""
Core RAG Pipeline — Upgraded
Query → Advanced Retrieval (HyDE + Multi-query + Cross-encoder) →
Query Decomposition → LLM → Structured Answer + Citations +
Related Questions + Confidence Decomposition
"""
import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict

import structlog

logger = structlog.get_logger()


class RAGPipeline:

    async def initialize(self):
        logger.info("Initializing RAG pipeline...")
        from rag.embeddings import generate_embedding
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, generate_embedding, "warmup")
        logger.info("RAG pipeline ready")

    async def query(self, query: str, session_id: Optional[str] = None, top_k: int = 5,
                    source_filter: Optional[List[str]] = None, fast_mode: bool = False) -> Dict:
        if not session_id:
            session_id = str(uuid.uuid4())

        reasoning_chain = [f"Received query: {query}"]

        # Detect if query is complex (multi-part) and decompose
        sub_queries = await self._decompose_query(query)
        if len(sub_queries) > 1:
            reasoning_chain.append(f"Query decomposed into {len(sub_queries)} sub-queries")

        # Retrieval — advanced (HyDE + multi-query) or fast (direct hybrid)
        from rag.advanced_retrieval import advanced_retriever
        contexts = await advanced_retriever.fused_retrieve(
            query, top_k=top_k,
            use_hyde=not fast_mode,
            use_multi_query=not fast_mode,
            use_compression=not fast_mode,
            source_filter=source_filter or None
        )
        mode_label = "fast (direct hybrid)" if fast_mode else "advanced (HyDE + multi-query + compression)"
        scope_label = f" | scoped to {len(source_filter)} source(s)" if source_filter else ""
        reasoning_chain.append(f"Retrieval [{mode_label}]{scope_label}: {len(contexts)} chunks")

        # If decomposed, retrieve for sub-queries too and merge
        if len(sub_queries) > 1:
            extra_contexts = await self._retrieve_sub_queries(sub_queries[1:], top_k=3, source_filter=source_filter)
            seen_keys = {r.get("chunk_id", r.get("text", "")[:80]) for r in contexts}
            for r in extra_contexts:
                key = r.get("chunk_id", r.get("text", "")[:80])
                if key not in seen_keys:
                    contexts.append(r)
                    seen_keys.add(key)
            reasoning_chain.append(f"Sub-query retrieval added {len(extra_contexts)} additional chunks")

        from memory.memory_manager import memory_manager
        history = await memory_manager.get_history(session_id)
        reasoning_chain.append(f"Loaded {len(history)} conversation turns from memory")

        # Run answer generation and related questions in parallel
        from verification.verifier import verifier
        answer_task = self._generate_answer(query, contexts, history)
        related_task = self._generate_related_questions(query, contexts)

        (answer, base_confidence), related_questions = await asyncio.gather(
            answer_task, related_task, return_exceptions=False
        )
        reasoning_chain.append("Generated answer + related questions (parallel)")

        # Confidence decomposition
        confidence_breakdown = self._decompose_confidence(answer, contexts, base_confidence)
        final_confidence = confidence_breakdown["overall"]
        reasoning_chain.append(
            f"Confidence: source_quality={confidence_breakdown['source_quality']:.2f}, "
            f"recency={confidence_breakdown['recency']:.2f}, "
            f"coverage={confidence_breakdown['coverage']:.2f}"
        )

        _, final_confidence = await verifier.verify(answer, contexts, final_confidence)
        reasoning_chain.append(f"Verification complete, final confidence: {final_confidence:.2f}")

        await memory_manager.add_turn(session_id, query, answer)

        return {
            "answer": answer,
            "sources": self._build_citations(contexts),
            "confidence": round(final_confidence, 3),
            "confidence_breakdown": confidence_breakdown,
            "reasoning_chain": reasoning_chain,
            "session_id": session_id,
            "related_questions": related_questions,
            "sub_queries": sub_queries if len(sub_queries) > 1 else [],
        }

    async def _decompose_query(self, query: str) -> List[str]:
        """
        Detect and decompose complex multi-part queries into sub-queries.
        Returns [original_query] if query is simple.
        """
        # Fast heuristic: only call LLM if query looks complex
        complex_indicators = ["and", "compare", "difference", "vs", "versus", "also", "additionally",
                               "explain", "what", "how", "why", "when", "who", "list", "describe"]
        words = query.lower().split()
        indicator_count = sum(1 for w in words if w in complex_indicators)

        if len(query) < 80 and indicator_count < 2:
            return [query]

        try:
            from utils.llm_client import chat_complete
            messages = [
                {"role": "system", "content": (
                    "Analyze if this query has multiple distinct parts that should be answered separately. "
                    "If it's a simple single question, output only: SIMPLE\n"
                    "If it has 2-4 distinct sub-questions, output each on its own line, no numbering. "
                    "Output at most 3 sub-questions."
                )},
                {"role": "user", "content": query},
            ]
            result = await chat_complete(messages, temperature=0.0, max_tokens=150)
            if result.strip().upper().startswith("SIMPLE"):
                return [query]
            sub_queries = [q.strip() for q in result.strip().split("\n") if q.strip() and len(q.strip()) > 10]
            if len(sub_queries) >= 2:
                return sub_queries[:3]
        except Exception as e:
            logger.warning("Query decomposition failed", error=str(e))

        return [query]

    async def _retrieve_sub_queries(self, sub_queries: List[str], top_k: int = 3,
                                     source_filter: Optional[List[str]] = None) -> List[Dict]:
        """Retrieve context for sub-queries in parallel."""
        from rag.embeddings import async_generate_embedding
        from rag.retriever import hybrid_retriever

        async def retrieve_one(q):
            emb = await async_generate_embedding(q)
            loop = asyncio.get_event_loop()
            return await loop.run_in_executor(None, hybrid_retriever.retrieve, q, top_k, emb, source_filter)

        results_list = await asyncio.gather(*[retrieve_one(q) for q in sub_queries], return_exceptions=True)
        merged = []
        for results in results_list:
            if isinstance(results, list):
                merged.extend(results)
        return merged

    async def _generate_answer(self, query: str, contexts: List[Dict], history: List[Dict]):
        if not contexts:
            context_text = "No specific documents found. Answer from general knowledge."
            confidence = 0.4
        else:
            parts = [f"[{i+1}] Source: {c.get('source','?')}\n{c.get('text','')[:600]}"
                     for i, c in enumerate(contexts)]
            context_text = "\n\n---\n\n".join(parts)
            confidence = 0.8

        messages = [{
            "role": "system",
            "content": (
                "You are GOAT-RAG, an expert knowledge assistant. "
                "Answer using the provided context. Cite sources as [1], [2] etc. "
                "If unsure, say so. Never make up facts. "
                "Be thorough but concise. Use markdown formatting for clarity."
            )
        }]
        for turn in history[-4:]:
            messages.append({"role": "user", "content": turn["query"]})
            messages.append({"role": "assistant", "content": turn["answer"]})
        messages.append({
            "role": "user",
            "content": f"Context:\n{context_text}\n\nQuestion: {query}"
        })

        try:
            from utils.llm_client import chat_complete
            answer = await chat_complete(messages, temperature=0.2, max_tokens=1500)
        except RuntimeError:
            answer = (
                "**No LLM API key configured.**\n\n"
                "To get answers, add your free Groq key to `.env`:\n"
                "```\nGROQ_API_KEY=gsk_your_key_here\n```\n"
                "Get a free key at **console.groq.com** — no credit card needed."
            )
            confidence = 0.0
        except Exception as e:
            logger.error("LLM failed", error=str(e))
            answer = f"Error generating answer: {str(e)}"
            confidence = 0.0

        return answer, confidence

    async def generate_answer_stream(self, query: str, contexts: List[Dict], history: List[Dict]):
        """Streaming version — yields text tokens."""
        if not contexts:
            context_text = "No specific documents found. Answer from general knowledge."
        else:
            parts = [f"[{i+1}] Source: {c.get('source','?')}\n{c.get('text','')[:600]}"
                     for i, c in enumerate(contexts)]
            context_text = "\n\n---\n\n".join(parts)

        messages = [{
            "role": "system",
            "content": (
                "You are GOAT-RAG, an expert knowledge assistant. "
                "Answer using the provided context. Cite sources as [1], [2] etc. "
                "If unsure, say so. Never make up facts. "
                "Be thorough but concise. Use markdown formatting for clarity."
            )
        }]
        for turn in history[-4:]:
            messages.append({"role": "user", "content": turn["query"]})
            messages.append({"role": "assistant", "content": turn["answer"]})
        messages.append({
            "role": "user",
            "content": f"Context:\n{context_text}\n\nQuestion: {query}"
        })

        from utils.llm_client import stream_chat_complete
        async for token in stream_chat_complete(messages, temperature=0.2, max_tokens=1500):
            yield token

    def _decompose_confidence(self, answer: str, contexts: List[Dict], base_confidence: float) -> Dict:
        """
        Break down confidence into three dimensions:
        - source_quality: how many/good sources were found
        - recency: how recent the sources are
        - coverage: how well the contexts cover the query
        """
        # Source quality: based on number and diversity of sources
        unique_sources = len({c.get("source", "") for c in contexts})
        source_quality = min(unique_sources / 3, 1.0) if contexts else 0.2

        # Recency: check timestamps
        now = datetime.now(timezone.utc)
        recency_scores = []
        for c in contexts:
            ts = c.get("timestamp", "")
            if ts:
                try:
                    doc_time = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                    if doc_time.tzinfo is None:
                        doc_time = doc_time.replace(tzinfo=timezone.utc)
                    age_days = (now - doc_time).days
                    recency_scores.append(max(0, 1.0 - age_days / 365))
                except Exception:
                    recency_scores.append(0.7)  # unknown age, assume moderate
        recency = sum(recency_scores) / len(recency_scores) if recency_scores else 0.5

        # Coverage: avg final_score of retrieved chunks, clamped to [0, 1]
        scores = [c.get("final_score", c.get("score", 0)) for c in contexts]
        raw_coverage = sum(scores) / len(scores) if scores else 0.3
        coverage = min(raw_coverage, 1.0)

        overall = round(
            0.35 * source_quality + 0.25 * recency + 0.40 * coverage,
            3
        )
        # Blend with base confidence, clamp to [0, 1]
        overall = round(min(0.5 * overall + 0.5 * base_confidence, 1.0), 3)

        return {
            "overall": overall,
            "source_quality": round(source_quality, 3),
            "recency": round(recency, 3),
            "coverage": round(coverage, 3),
        }

    async def _generate_related_questions(self, query: str, contexts: List[Dict]) -> List[str]:
        """
        Generate 3 related questions the user might want to ask next,
        grounded in what's actually in the knowledge base.
        """
        if not contexts:
            return []
        try:
            from utils.llm_client import chat_complete
            ctx_snippet = "\n".join(c.get("text", "")[:200] for c in contexts[:3])
            messages = [
                {"role": "system", "content": "Based on the question and context, generate exactly 3 concise follow-up questions the user might want to ask. Output ONLY the 3 questions, one per line, no numbering, no extra text."},
                {"role": "user", "content": f"Original question: {query}\n\nContext snippet:\n{ctx_snippet}"},
            ]
            result = await chat_complete(messages, temperature=0.6, max_tokens=150)
            questions = [q.strip().lstrip("0123456789.-) ") for q in result.strip().split("\n") if q.strip() and "?" in q]
            return questions[:3]
        except Exception as e:
            logger.warning("Related questions generation failed", error=str(e))
            return []

    def _build_citations(self, contexts: List[Dict]) -> List[Dict]:
        seen, citations = set(), []
        for i, ctx in enumerate(contexts):
            source = ctx.get("source", "unknown")
            if source not in seen:
                seen.add(source)
                citations.append({
                    "index": i + 1,
                    "source": source,
                    "doc_type": ctx.get("doc_type", "text"),
                    "timestamp": ctx.get("timestamp", ""),
                    "relevance_score": round(ctx.get("final_score", ctx.get("score", 0)), 3),
                    "excerpt": ctx.get("text", "")[:200] + "...",
                    "compressed": ctx.get("compressed", False),
                })
        return citations


rag_pipeline = RAGPipeline()
