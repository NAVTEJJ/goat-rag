"""API Router — all endpoints."""
import json
import asyncio
import structlog
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional, List

from rag.pipeline import rag_pipeline
from ingestion.pipeline import ingestion_pipeline
from agents.orchestrator import agent_orchestrator
from knowledge_graph.graph_manager import graph_manager
from utils.llm_client import AVAILABLE_MODELS, set_request_model

logger = structlog.get_logger()
router = APIRouter()


# ── Request / Response Models ──────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = None
    use_agents: bool = False
    top_k: int = Field(5, ge=1, le=20)
    model: Optional[str] = None
    source_filter: Optional[List[str]] = None
    fast_mode: bool = False  # skip HyDE/multi-query/compression to save LLM calls


class QueryResponse(BaseModel):
    model_config = {"protected_namespaces": ()}

    answer: str
    sources: List[dict]
    confidence: float
    confidence_breakdown: dict = {}
    reasoning_chain: List[str]
    session_id: str
    model_used: str
    related_questions: List[str] = []
    sub_queries: List[str] = []


class ResearchRequest(BaseModel):
    topic: str = Field(..., min_length=3, max_length=1000)
    depth: int = Field(2, ge=1, le=5)
    session_id: Optional[str] = None
    model: Optional[str] = None


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/models")
async def get_models():
    """Return all available free LLM models."""
    return {"models": AVAILABLE_MODELS}


@router.get("/sources")
async def get_sources():
    """Return all ingested sources."""
    from database.sources_registry import sources_registry
    return {"sources": sources_registry.list_all(), "total": sources_registry.count()}


@router.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """Main RAG query endpoint."""
    logger.info("Query received", query=request.query[:80])

    # Set per-request model override if provided
    if request.model:
        set_request_model(request.model)

    try:
        if request.use_agents:
            result = await agent_orchestrator.run(request.query, request.session_id)
        else:
            result = await rag_pipeline.query(request.query, request.session_id, request.top_k,
                                               source_filter=request.source_filter or None,
                                               fast_mode=request.fast_mode)

        from utils.llm_client import get_model_name
        result["model_used"] = get_model_name()
        return result
    except Exception as e:
        logger.error("Query failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/query/stream")
async def query_stream(request: QueryRequest):
    """
    Streaming RAG query — returns Server-Sent Events.
    Events: status (thought bubbles), token (answer chunks), done (metadata).
    """
    if request.model:
        set_request_model(request.model)

    async def event_generator():
        session_id = request.session_id or __import__("uuid").uuid4().__str__()

        def sse(event_type: str, data: dict) -> str:
            return f"data: {json.dumps({'type': event_type, **data})}\n\n"

        try:
            yield sse("status", {"text": "🔍 Running advanced retrieval (HyDE + multi-query)..."})

            from rag.advanced_retrieval import advanced_retriever
            use_advanced = not request.fast_mode
            if request.fast_mode:
                yield sse("status", {"text": "⚡ Fast mode — direct retrieval..."})
            else:
                yield sse("status", {"text": "🔍 Running advanced retrieval (HyDE + multi-query)..."})
            contexts = await advanced_retriever.fused_retrieve(
                request.query, top_k=request.top_k,
                use_hyde=use_advanced, use_multi_query=use_advanced, use_compression=use_advanced,
                source_filter=request.source_filter or None
            )
            scope_msg = f" (scoped to {len(request.source_filter)} source(s))" if request.source_filter else ""
            yield sse("status", {"text": f"✅ Found {len(contexts)} relevant chunks{scope_msg}"})

            sub_queries = await rag_pipeline._decompose_query(request.query)
            if len(sub_queries) > 1:
                yield sse("status", {"text": f"🧩 Query decomposed into {len(sub_queries)} sub-questions"})

            from memory.memory_manager import memory_manager
            history = await memory_manager.get_history(session_id)
            yield sse("status", {"text": "⚡ Generating answer..."})

            # Start related questions in background immediately — will be ready by the time streaming finishes
            related_task = asyncio.create_task(
                rag_pipeline._generate_related_questions(request.query, contexts)
            )

            full_answer = ""
            async for token in rag_pipeline.generate_answer_stream(request.query, contexts, history):
                full_answer += token
                yield sse("token", {"text": token})

            # Post-processing — related questions task is likely already done
            confidence_breakdown = rag_pipeline._decompose_confidence(full_answer, contexts, 0.8)
            from verification.verifier import verifier
            _, final_confidence = await verifier.verify(full_answer, contexts, confidence_breakdown["overall"])
            confidence_breakdown["overall"] = round(final_confidence, 3)

            try:
                related_questions = await asyncio.wait_for(related_task, timeout=5.0)
            except Exception:
                related_questions = []
            await memory_manager.add_turn(session_id, request.query, full_answer)

            from utils.llm_client import get_model_name
            yield sse("done", {
                "sources": rag_pipeline._build_citations(contexts),
                "confidence": round(final_confidence, 3),
                "confidence_breakdown": confidence_breakdown,
                "reasoning_chain": [
                    f"Advanced retrieval → {len(contexts)} chunks",
                    f"Confidence: {confidence_breakdown}",
                    "Streaming generation complete",
                ],
                "session_id": session_id,
                "model_used": get_model_name(),
                "related_questions": related_questions,
                "sub_queries": sub_queries if len(sub_queries) > 1 else [],
            })
        except Exception as e:
            logger.error("Streaming query failed", error=str(e))
            yield sse("error", {"text": str(e)})

    return StreamingResponse(event_generator(), media_type="text/event-stream",
                              headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.delete("/sources/{doc_id}")
async def delete_source(doc_id: str):
    """Delete a source and all its data from vector store, keyword store, and registry."""
    from database.sources_registry import sources_registry
    from database.vector_store.store import vector_store
    from database.metadata_store.keyword_store import keyword_store

    deleted = sources_registry.delete(doc_id)
    vector_store().delete_embeddings(doc_id)
    keyword_store().delete_by_doc_id(doc_id)

    if not deleted:
        raise HTTPException(status_code=404, detail="Source not found")
    return {"status": "deleted", "doc_id": doc_id}


@router.post("/sources/purge_stale")
async def purge_stale_sources():
    """Remove data from vector/keyword stores that no longer exists in the sources registry."""
    from database.sources_registry import sources_registry
    from database.vector_store.store import vector_store
    from database.metadata_store.keyword_store import keyword_store

    valid_ids = sources_registry.get_all_doc_ids()
    vec_removed = vector_store().purge_stale(valid_ids)
    kw_removed = keyword_store().purge_stale(valid_ids)
    return {"status": "purged", "vectors_removed": vec_removed, "keywords_removed": kw_removed}


@router.post("/upload_document")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(None),
    url: Optional[str] = Form(None),
    text: Optional[str] = Form(None),
):
    """Upload and ingest a document."""
    if not any([file, url, text]):
        raise HTTPException(status_code=400, detail="Provide file, url, or text")

    try:
        if file:
            content = await file.read()
            doc_id = await ingestion_pipeline.ingest_file(
                content, file.filename, file.content_type
            )
        elif url:
            doc_id = await ingestion_pipeline.ingest_url(url)
        else:
            doc_id = await ingestion_pipeline.ingest_text(text)

        return {"status": "ingested", "document_id": doc_id}
    except Exception as e:
        logger.error("Ingestion failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/research_task")
async def research_task(request: ResearchRequest, background_tasks: BackgroundTasks):
    """Launch autonomous research workflow."""
    logger.info("Research task", topic=request.topic)

    if request.model:
        set_request_model(request.model)

    try:
        result = await agent_orchestrator.research(request.topic, request.depth, request.session_id)
        return result
    except Exception as e:
        logger.error("Research failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/knowledge_graph")
async def get_knowledge_graph(limit: int = 100):
    """Return knowledge graph data for visualization."""
    try:
        graph_data = await graph_manager.get_graph_data(limit)
        return graph_data
    except Exception as e:
        logger.error("Graph retrieval failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/sessions/{session_id}/history")
async def get_session_history(session_id: str):
    """Get conversation history for a session."""
    from memory.memory_manager import memory_manager
    history = await memory_manager.get_history(session_id)
    return {"session_id": session_id, "history": history}
