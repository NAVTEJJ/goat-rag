"""
Document Ingestion Pipeline
Supports: PDF, web pages, YouTube, audio, plain text, images
"""
import asyncio
import io
import mimetypes
from pathlib import Path
from typing import Optional, List, Dict, Any

import structlog

from utils.text_utils import clean_text, chunk_text, generate_doc_id, now_iso
from rag.embeddings import batch_generate_embeddings
from database.vector_store.store import vector_store
from database.metadata_store.keyword_store import keyword_store
from knowledge_graph.graph_manager import graph_manager

logger = structlog.get_logger()


class IngestionPipeline:
    """End-to-end document ingestion."""

    async def _process_chunks(self, text: str, source: str, doc_type: str, extra_meta: Dict = None) -> str:
        """Core pipeline: deduplicate → chunk → auto-tag → embed → store."""
        doc_id = generate_doc_id()
        text = clean_text(text)
        if not text:
            raise ValueError("No content extracted from document")

        # Duplicate detection — check if semantically similar content exists
        is_duplicate = await self._check_duplicate(text, source)
        if is_duplicate:
            logger.warning("Duplicate document detected, skipping ingestion", source=source)
            return f"duplicate_{generate_doc_id()}"

        # Auto-tagging + summary (async, non-blocking)
        tags, summary = await self._auto_tag(text[:2000], source)
        logger.info("Auto-tagged document", source=source, tags=tags)

        from utils.config import settings
        chunks = chunk_text(text, settings.MAX_CHUNK_SIZE, settings.CHUNK_OVERLAP)
        logger.info("Chunked document", chunks=len(chunks), source=source)

        timestamp = now_iso()
        metadata_list = []
        texts = []
        for i, chunk in enumerate(chunks):
            meta = {
                "document_id": doc_id,
                "chunk_id": f"{doc_id}_{i}",
                "chunk_index": i,
                "source": source,
                "doc_type": doc_type,
                "timestamp": timestamp,
                "text": chunk,
                "topic": tags[0] if tags else "",
                "tags": tags,
                "summary": summary,
                "entities": [],
                **(extra_meta or {}),
            }
            metadata_list.append(meta)
            texts.append(chunk)

        # Generate embeddings
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(None, batch_generate_embeddings, texts)

        # Store in vector DB
        vs = vector_store()
        vs.store_embeddings(embeddings, metadata_list)

        # Store in keyword index
        ks = keyword_store()
        ks.index_documents(metadata_list)

        # Build knowledge graph
        await graph_manager.process_document(text[:3000], {"source": source, "document_id": doc_id})

        logger.info("Document ingested", doc_id=doc_id, chunks=len(chunks), tags=tags)

        # Register source for the sources panel
        from database.sources_registry import sources_registry
        size = len(text.encode("utf-8", errors="replace"))
        sources_registry.add(doc_id, source, doc_type, size, tags=tags, summary=summary)

        return doc_id

    async def _check_duplicate(self, text: str, source: str) -> bool:
        """
        Check if semantically similar content already exists in the vector store.
        Uses embedding similarity of document fingerprint (first 500 chars).
        """
        try:
            from rag.embeddings import async_generate_embedding
            from database.vector_store.store import vector_store as get_vs
            fingerprint = text[:500]
            emb = await async_generate_embedding(fingerprint)
            vs = get_vs()
            results = vs.query_embeddings(emb, top_k=1)
            if results:
                top_score = results[0].get("score", 0)
                top_source = results[0].get("source", "")
                # If very high similarity AND same source name, it's a duplicate
                if top_score > 0.97 and top_source == source:
                    return True
                # If extremely similar content from any source
                if top_score > 0.99:
                    return True
        except Exception as e:
            logger.warning("Duplicate check failed", error=str(e))
        return False

    async def _auto_tag(self, text: str, source: str):
        """
        Use LLM to generate tags and a 2-sentence summary for the document.
        Falls back gracefully if LLM unavailable.
        """
        try:
            from utils.llm_client import chat_complete
            messages = [
                {"role": "system", "content": (
                    "Analyze this document excerpt. Output:\n"
                    "TAGS: comma-separated list of 3-5 topic tags (single words or short phrases)\n"
                    "SUMMARY: exactly 2 sentences describing the document content\n"
                    "Output only those two lines, no other text."
                )},
                {"role": "user", "content": f"Source: {source}\n\n{text[:1500]}"},
            ]
            result = await chat_complete(messages, temperature=0.1, max_tokens=150)
            tags, summary = [], ""
            for line in result.strip().split("\n"):
                if line.startswith("TAGS:"):
                    tags = [t.strip().lower() for t in line[5:].split(",") if t.strip()][:5]
                elif line.startswith("SUMMARY:"):
                    summary = line[8:].strip()
            return tags, summary
        except Exception as e:
            logger.warning("Auto-tagging failed", error=str(e))
            return [], ""

    async def ingest_text(self, text: str, source: str = "manual_input") -> str:
        return await self._process_chunks(text, source, "text")

    async def ingest_file(self, content: bytes, filename: str, content_type: str) -> str:
        ext = Path(filename).suffix.lower()
        text = ""
        if ext == ".pdf" or "pdf" in (content_type or ""):
            text = self._extract_pdf(content)
        elif ext in [".txt", ".md"]:
            text = content.decode("utf-8", errors="replace")
        elif ext in [".docx"]:
            text = self._extract_docx(content)
        elif ext in [".png", ".jpg", ".jpeg", ".webp"]:
            text = await self._extract_image(content)
        elif ext in [".mp3", ".wav", ".m4a"]:
            text = await self._transcribe_audio(content, filename)
        else:
            # Try to decode as text
            text = content.decode("utf-8", errors="replace")

        return await self._process_chunks(text, filename, ext.lstrip("."))

    async def ingest_url(self, url: str) -> str:
        if "youtube.com" in url or "youtu.be" in url:
            text = await self._extract_youtube(url)
        else:
            text = await self._extract_webpage(url)
        return await self._process_chunks(text, url, "web")

    def _extract_pdf(self, content: bytes) -> str:
        try:
            import pdfplumber
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                pages = [p.extract_text() or "" for p in pdf.pages]
                return "\n\n".join(pages)
        except Exception:
            try:
                import PyPDF2
                reader = PyPDF2.PdfReader(io.BytesIO(content))
                return "\n".join(p.extract_text() or "" for p in reader.pages)
            except Exception as e:
                logger.error("PDF extraction failed", error=str(e))
                return ""

    def _extract_docx(self, content: bytes) -> str:
        try:
            from docx import Document
            doc = Document(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception as e:
            logger.error("DOCX extraction failed", error=str(e))
            return ""

    async def _extract_webpage(self, url: str) -> str:
        try:
            import httpx
            from bs4 import BeautifulSoup
            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
                resp = await client.get(url, headers={"User-Agent": "GOAT-RAG/1.0"})
                soup = BeautifulSoup(resp.text, "lxml")
                for tag in soup(["script", "style", "nav", "footer", "header"]):
                    tag.decompose()
                return soup.get_text(separator="\n", strip=True)
        except Exception as e:
            logger.error("Webpage extraction failed", url=url, error=str(e))
            return ""

    async def _extract_youtube(self, url: str) -> str:
        try:
            import yt_dlp
            import tempfile, os
            with tempfile.TemporaryDirectory() as tmpdir:
                ydl_opts = {
                    "format": "bestaudio/best",
                    "outtmpl": f"{tmpdir}/audio.%(ext)s",
                    "quiet": True,
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    title = info.get("title", "YouTube Video")
                    # Transcribe
                    for f in os.listdir(tmpdir):
                        audio_path = f"{tmpdir}/{f}"
                        with open(audio_path, "rb") as af:
                            text = await self._transcribe_audio(af.read(), f)
                        return f"Title: {title}\n\n{text}"
        except Exception as e:
            logger.error("YouTube extraction failed", error=str(e))
            return ""

    async def _transcribe_audio(self, content: bytes, filename: str) -> str:
        try:
            import whisper, tempfile, os
            with tempfile.NamedTemporaryFile(suffix=Path(filename).suffix, delete=False) as f:
                f.write(content)
                tmp_path = f.name
            model = whisper.load_model("base")
            result = model.transcribe(tmp_path)
            os.unlink(tmp_path)
            return result.get("text", "")
        except Exception as e:
            logger.error("Audio transcription failed", error=str(e))
            return "[Audio transcription unavailable]"

    async def _extract_image(self, content: bytes) -> str:
        try:
            import base64
            from openai import AsyncOpenAI
            from utils.config import settings
            if not settings.OPENAI_API_KEY or not settings.OPENAI_API_KEY.startswith("sk-"):
                return "[Image description unavailable — set OPENAI_API_KEY in .env to enable image analysis]"
            client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
            b64 = base64.b64encode(content).decode()
            resp = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        {"type": "text", "text": "Describe this image in detail for knowledge extraction."},
                    ],
                }],
                max_tokens=500,
            )
            return resp.choices[0].message.content
        except Exception as e:
            logger.error("Image extraction failed", error=str(e))
            return "[Image description unavailable]"


ingestion_pipeline = IngestionPipeline()
