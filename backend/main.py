"""
GOAT-RAG Backend — Main FastAPI Application
"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import structlog
import uvicorn
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.routes import router
from utils.config import settings
from utils.logger import setup_logging

setup_logging()
logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    logger.info("GOAT-RAG starting up...", version="1.0.0")

    # Initialize embedding model
    from rag.pipeline import rag_pipeline
    await rag_pipeline.initialize()

    # Pre-warm cross-encoder in background (non-blocking — download ~70MB on first run)
    async def _warm_cross_encoder():
        try:
            from rag.retriever import hybrid_retriever
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, hybrid_retriever._get_cross_encoder)
            logger.info("Cross-encoder pre-warmed")
        except Exception as e:
            logger.warning("Cross-encoder pre-warm failed (will retry on first query)", error=str(e))

    asyncio.create_task(_warm_cross_encoder())
    logger.info("All services initialized")
    yield
    logger.info("GOAT-RAG shutting down...")


app = FastAPI(
    title="GOAT-RAG — Autonomous Knowledge Intelligence Platform",
    description="Production-grade RAG system with multi-agent reasoning",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow_origins cannot be ["*"] when allow_credentials=True (CORS spec + Starlette validation)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_middleware(request: Request, call_next):
    """Log all requests with timing."""
    request_id = str(uuid.uuid4())[:8]
    start = time.time()
    logger.info(">> Request", method=request.method, path=request.url.path, id=request_id)
    try:
        response = await call_next(request)
        elapsed = round((time.time() - start) * 1000, 2)
        logger.info("<< Response", status=response.status_code, ms=elapsed, id=request_id)
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as e:
        logger.error("Request failed", error=str(e), id=request_id)
        return JSONResponse(status_code=500, content={"error": "Internal server error", "request_id": request_id})


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception", error=str(exc))
    return JSONResponse(status_code=500, content={"error": "An unexpected error occurred"})


# Include all routes
app.include_router(router, prefix="/api/v1")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "GOAT-RAG", "version": "1.0.0"}


@app.get("/")
async def root():
    return {
        "service": "GOAT-RAG — Autonomous Knowledge Intelligence Platform",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.BACKEND_HOST,
        port=settings.BACKEND_PORT,
        reload=settings.APP_ENV == "development",
        log_level="info",
    )
