"""
LLM Client — automatically uses Groq (free) or OpenAI.
Priority: Groq → OpenAI → error with helpful message.
Supports per-request model override via ContextVar.
"""
from contextvars import ContextVar
from typing import Optional, List, Dict
import structlog

logger = structlog.get_logger()

_client = None
_provider = None

# Per-request model override (set once at request start, propagates through all nested calls)
_model_override: ContextVar[Optional[str]] = ContextVar("model_override", default=None)

# All free models available on Groq (verified as of 2025)
AVAILABLE_MODELS: List[Dict] = [
    {
        "id": "llama-3.3-70b-versatile",
        "name": "Llama 3.3 70B",
        "description": "Best all-rounder — Fast • High quality • Free",
        "context": "128K",
        "recommended": True,
    },
    {
        "id": "deepseek-r1-distill-llama-70b",
        "name": "DeepSeek R1 70B",
        "description": "Best reasoning — Deep analysis • Research • Free",
        "context": "128K",
        "recommended": True,
    },
    {
        "id": "compound-beta",
        "name": "Compound Beta",
        "description": "Agentic tasks — Multi-step reasoning • Tool use • Free",
        "context": "128K",
        "recommended": False,
    },
    {
        "id": "llama-3.1-8b-instant",
        "name": "Llama 3.1 8B Instant",
        "description": "Fastest — Quick Q&A • Low latency • Free",
        "context": "128K",
        "recommended": False,
    },
    {
        "id": "gemma2-9b-it",
        "name": "Gemma 2 9B",
        "description": "Google model — Efficient • Instruction-tuned • Free",
        "context": "8K",
        "recommended": False,
    },
    {
        "id": "llama-3.2-90b-vision-preview",
        "name": "Llama 3.2 90B Vision",
        "description": "Vision + text — Multimodal • Largest • Free",
        "context": "128K",
        "recommended": False,
    },
]


def set_request_model(model_id: str) -> None:
    """Override the LLM model for the current async request context."""
    _model_override.set(model_id)


def get_llm_client():
    """Return configured LLM client. Groq first, OpenAI as fallback."""
    global _client, _provider
    if _client:
        return _client, _provider

    from utils.config import settings

    # Try Groq first (free)
    if settings.GROQ_API_KEY and settings.GROQ_API_KEY.startswith("gsk_"):
        try:
            from groq import AsyncGroq
            _client = AsyncGroq(api_key=settings.GROQ_API_KEY)
            _provider = "groq"
            logger.info("Using Groq (free tier)", model=settings.LLM_MODEL)
            return _client, _provider
        except ImportError:
            logger.warning("groq package not installed, trying OpenAI...")

    # Fallback: OpenAI
    if settings.OPENAI_API_KEY and settings.OPENAI_API_KEY.startswith("sk-"):
        try:
            from openai import AsyncOpenAI
            _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            _provider = "openai"
            logger.info("Using OpenAI", model=settings.LLM_MODEL)
            return _client, _provider
        except ImportError:
            pass

    logger.error("No LLM API key found! Add GROQ_API_KEY to your .env file.")
    raise RuntimeError(
        "No LLM API key configured.\n"
        "→ Get a FREE Groq key at: console.groq.com\n"
        "→ Then add it to your .env file: GROQ_API_KEY=gsk_..."
    )


def get_model_name() -> str:
    """Return model name — respects per-request override, falls back to config."""
    override = _model_override.get()
    if override:
        return override
    from utils.config import settings
    return settings.LLM_MODEL


async def chat_complete(messages: list, temperature: float = 0.3, max_tokens: int = 1500) -> str:
    """Universal chat completion — works with Groq or OpenAI."""
    client, provider = get_llm_client()
    model = get_model_name()

    try:
        resp = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content
    except Exception as e:
        logger.error("LLM call failed", provider=provider, model=model, error=str(e))
        raise


async def stream_chat_complete(messages: list, temperature: float = 0.3, max_tokens: int = 1500):
    """Streaming chat completion — yields text chunks as they arrive."""
    client, provider = get_llm_client()
    model = get_model_name()

    try:
        stream = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta
            if delta and delta.content:
                yield delta.content
    except Exception as e:
        logger.error("Streaming LLM call failed", provider=provider, model=model, error=str(e))
        raise
