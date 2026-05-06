"""
Multi-Agent Orchestrator — uses Groq (free) or OpenAI
Depth-aware research: scales sources, context, tokens, and report structure with depth 1-5.
"""
import asyncio
import uuid
from typing import Optional, List, Dict

import structlog

logger = structlog.get_logger()

# ── Depth scaling tables ───────────────────────────────────────────────────────
_DDG_RESULTS   = [2,  4,  6,  8,  10]   # DuckDuckGo result count per depth
_PAGES_SCRAPE  = [1,  3,  5,  7,   9]   # Pages actually fetched
_CHARS_PAGE    = [1000, 2000, 3500, 5000, 8000]   # Max chars per scraped page
_WIKI_CHARS    = [2000, 3500, 6000, 10000, 15000] # Max Wikipedia chars
_RETRIEVE_K    = [3,  6,  10, 14,  20]   # KB retrieval top-k
_CTX_COUNT     = [3,  6,  10, 14,  20]   # Contexts passed to _write_report
_CTX_CHARS     = [200, 400, 600, 800, 1000] # Chars per context chunk
_REPORT_TOKENS = [800, 1500, 2500, 4000, 6000] # max_tokens for report

def _d(table: list, depth: int) -> int:
    """Safe depth-indexed lookup (depth 1-5)."""
    return table[max(0, min(depth - 1, 4))]


class AgentOrchestrator:

    # ── Public: multi-agent run ────────────────────────────────────────────────

    async def run(self, query: str, session_id: Optional[str] = None) -> Dict:
        if not session_id:
            session_id = str(uuid.uuid4())
        reasoning_chain = []

        plan = await self._plan(query)
        reasoning_chain.append(f"Planner created {len(plan['tasks'])} tasks")

        contexts = await self._retrieve(query)
        reasoning_chain.append(f"Retriever gathered {len(contexts)} context chunks")

        insights = await self._analyze(query, contexts)
        reasoning_chain.append(f"Analyzer extracted {len(insights)} insights")

        answer_a = await self._write(query, contexts, insights, "analytical")
        answer_b = await self._write(query, contexts, insights, "concise")
        reasoning_chain.append("Writer generated two candidate answers")

        best = await self._judge(query, answer_a, answer_b)
        reasoning_chain.append("Judge selected best answer")

        from verification.verifier import verifier
        _, confidence = await verifier.verify(best, contexts, 0.8)
        reasoning_chain.append(f"Verifier confidence: {confidence:.2f}")

        from memory.memory_manager import memory_manager
        await memory_manager.add_turn(session_id, query, best)

        from rag.pipeline import rag_pipeline
        return {
            "answer": best,
            "sources": rag_pipeline._build_citations(contexts),
            "confidence": round(confidence, 3),
            "reasoning_chain": reasoning_chain,
            "session_id": session_id,
        }

    # ── Public: autonomous research ───────────────────────────────────────────

    async def research(self, topic: str, depth: int = 2, session_id: Optional[str] = None) -> Dict:
        depth = max(1, min(depth, 5))
        if not session_id:
            session_id = str(uuid.uuid4())

        depth_labels = ["", "Quick Scan", "Standard", "Deep Dive", "Thorough", "Exhaustive"]
        steps = [f"🚀 Starting {depth_labels[depth]} research (depth {depth}/5): {topic}"]

        # ── Step 1: KB retrieval ──────────────────────────────────────────────
        top_k = _d(_RETRIEVE_K, depth)
        contexts = await self._retrieve(topic, top_k=top_k)
        steps.append(f"📚 Found {len(contexts)} documents in knowledge base (top-{top_k})")

        # ── Step 2: Web research (always at depth>=3; only if KB sparse otherwise) ─
        should_fetch_web = depth >= 3 or len(contexts) < 3
        if should_fetch_web:
            steps.append(f"🌐 Fetching web sources (depth {depth} → {_d(_DDG_RESULTS, depth)} results)…")
            web_text = await self._web_research(topic, depth)
            if web_text:
                from ingestion.pipeline import ingestion_pipeline
                await ingestion_pipeline.ingest_text(web_text, f"research_{topic[:40]}")
                contexts = await self._retrieve(topic, top_k=top_k)
                steps.append(f"✅ Web content ingested — {len(contexts)} sources now available")
            else:
                steps.append("⚠️ Web fetch returned no content, using KB only")

        # ── Step 3: Multi-angle research at depth >= 3 ───────────────────────
        if depth >= 3:
            angles = self._get_research_angles(topic, depth)
            steps.append(f"🔍 Multi-angle search: {len(angles)} additional queries")
            angle_texts = await asyncio.gather(
                *[self._web_research(angle, depth=2) for angle in angles],
                return_exceptions=True
            )
            extra_text = ""
            for angle, text in zip(angles, angle_texts):
                if isinstance(text, str) and text:
                    extra_text += f"\n\n=== {angle} ===\n{text[:2000]}"
            if extra_text:
                from ingestion.pipeline import ingestion_pipeline
                await ingestion_pipeline.ingest_text(extra_text, f"research_angles_{topic[:30]}")
                contexts = await self._retrieve(topic, top_k=top_k)
                steps.append(f"✅ Multi-angle content added — {len(contexts)} total sources")

        # ── Step 4: Insight extraction ────────────────────────────────────────
        insights = await self._analyze(topic, contexts)
        steps.append(f"💡 Extracted {len(insights)} key insights from sources")

        # ── Step 5: Generate report ────────────────────────────────────────────
        steps.append(f"✍️ Generating {'comprehensive ' if depth >= 4 else ''}research report…")
        report = await self._write_report(topic, contexts, insights, depth)
        steps.append("📋 Report generated")

        # ── Step 6: Verify ────────────────────────────────────────────────────
        from verification.verifier import verifier
        _, confidence = await verifier.verify(report, contexts, 0.8)
        steps.append(f"✅ Verified — confidence: {confidence:.2f}")

        from rag.pipeline import rag_pipeline
        return {
            "topic": topic,
            "report": report,
            "sources": rag_pipeline._build_citations(contexts),
            "confidence": round(confidence, 3),
            "steps": steps,
            "session_id": session_id,
            "depth": depth,
            "depth_label": depth_labels[depth],
        }

    # ── Private: agent sub-tasks ───────────────────────────────────────────────

    async def _plan(self, query: str) -> Dict:
        tasks = [{"type": "retrieve"}, {"type": "analyze"}, {"type": "verify"}]
        return {"query": query, "tasks": tasks}

    async def _retrieve(self, query: str, top_k: int = 8) -> List[Dict]:
        from rag.embeddings import async_generate_embedding
        from rag.retriever import hybrid_retriever
        emb = await async_generate_embedding(query)
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, hybrid_retriever.retrieve, query, top_k, emb)

    async def _analyze(self, query: str, contexts: List[Dict]) -> List[str]:
        insights = []
        for ctx in contexts[:8]:
            sentences = ctx.get("text", "").split(".")
            for s in sentences:
                s = s.strip()
                if len(s) > 40:
                    insights.append(s)
                    break
        return insights[:10]

    async def _write(self, query: str, contexts: List[Dict], insights: List[str], style: str) -> str:
        ctx_text = "\n".join(c.get("text", "")[:400] for c in contexts[:4])
        ins_text = "\n".join(f"- {i}" for i in insights)
        messages = [
            {"role": "system", "content": "You are a precise research assistant."},
            {"role": "user", "content": f"Answer in a {style} style.\nQuestion: {query}\n\nContext:\n{ctx_text}\n\nInsights:\n{ins_text}"}
        ]
        try:
            from utils.llm_client import chat_complete
            return await chat_complete(messages, temperature=0.3, max_tokens=800)
        except Exception as e:
            return f"Answer generation failed: {e}"

    async def _judge(self, query: str, a: str, b: str) -> str:
        messages = [
            {"role": "system", "content": "You are a neutral judge. Pick the better answer and return only its text."},
            {"role": "user", "content": f"Question: {query}\n\nAnswer A:\n{a}\n\nAnswer B:\n{b}\n\nReturn the better answer text directly."}
        ]
        try:
            from utils.llm_client import chat_complete
            result = await chat_complete(messages, temperature=0.1, max_tokens=1000)
            return result if len(result) > 50 else a
        except Exception:
            return a

    # ── Private: web research (depth-aware) ───────────────────────────────────

    async def _web_research(self, topic: str, depth: int = 2) -> str:
        """Depth-scaled web research: DuckDuckGo → scrape pages + Wikipedia."""
        depth = max(1, min(depth, 5))
        ddg_count  = _d(_DDG_RESULTS, depth)
        page_count = _d(_PAGES_SCRAPE, depth)
        chars_page = _d(_CHARS_PAGE, depth)
        wiki_chars = _d(_WIKI_CHARS, depth)

        texts = []

        # 1. DuckDuckGo search + scrape
        try:
            from duckduckgo_search import DDGS
            import httpx
            from bs4 import BeautifulSoup

            with DDGS() as ddgs:
                results = list(ddgs.text(topic, max_results=ddg_count))

            async def fetch_page(url: str) -> str:
                try:
                    async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
                        resp = await client.get(url, headers={"User-Agent": "GOAT-RAG/2.0"})
                        soup = BeautifulSoup(resp.text, "lxml")
                        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "ads"]):
                            tag.decompose()
                        return soup.get_text(separator="\n", strip=True)[:chars_page]
                except Exception:
                    return ""

            if results:
                urls = [r.get("href", "") for r in results if r.get("href")]
                pages = await asyncio.gather(
                    *[fetch_page(u) for u in urls[:page_count]],
                    return_exceptions=True
                )
                for result, page_text in zip(results[:page_count], pages):
                    if isinstance(page_text, str) and page_text:
                        texts.append(
                            f"Source: {result.get('href', 'web')}\n"
                            f"Title: {result.get('title', '')}\n"
                            f"{page_text}"
                        )
                    elif result.get("body"):
                        texts.append(
                            f"Source: {result.get('href', 'web')}\n"
                            f"Title: {result.get('title', '')}\n"
                            f"{result.get('body', '')}"
                        )
                logger.info("DuckDuckGo search complete", results=len(results), depth=depth)
        except ImportError:
            logger.warning("duckduckgo_search not installed, falling back to Wikipedia")
        except Exception as e:
            logger.warning("DuckDuckGo search failed", error=str(e))

        # 2. Wikipedia (always, depth-scaled)
        try:
            import httpx
            from bs4 import BeautifulSoup
            from urllib.parse import quote
            url = f"https://en.wikipedia.org/wiki/{quote(topic.replace(' ', '_'))}"
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url)
                soup = BeautifulSoup(resp.text, "lxml")
                for tag in soup(["script", "style", "nav", "footer", "table.navbox"]):
                    tag.decompose()
                wiki_text = soup.get_text(separator="\n", strip=True)[:wiki_chars]
                if wiki_text:
                    texts.append(f"Source: Wikipedia — {topic}\n{wiki_text}")
        except Exception as e:
            logger.warning("Wikipedia fetch failed", error=str(e))

        # 3. At depth>=4: also fetch Wikipedia disambiguation/related articles
        if depth >= 4 and texts:
            try:
                import httpx
                from bs4 import BeautifulSoup
                search_url = f"https://en.wikipedia.org/w/index.php?search={topic.replace(' ', '+')}&limit=3"
                async with httpx.AsyncClient(timeout=10) as client:
                    resp = await client.get(search_url)
                    soup = BeautifulSoup(resp.text, "lxml")
                    related_links = [
                        "https://en.wikipedia.org" + a["href"]
                        for a in soup.select(".mw-search-result-heading a")[:2]
                        if a.get("href", "").startswith("/wiki/")
                    ]
                for link in related_links:
                    try:
                        async with httpx.AsyncClient(timeout=10) as client:
                            r = await client.get(link)
                            s = BeautifulSoup(r.text, "lxml")
                            for tag in s(["script", "style", "nav", "footer"]):
                                tag.decompose()
                            extra = s.get_text(separator="\n", strip=True)[:3000]
                            if extra:
                                texts.append(f"Source: Wikipedia related — {link}\n{extra}")
                    except Exception:
                        pass
            except Exception as e:
                logger.warning("Wikipedia related fetch failed", error=str(e))

        # Cap total combined text sensibly
        max_combined = {1: 5000, 2: 10000, 3: 20000, 4: 35000, 5: 60000}[depth]
        combined = "\n\n---\n\n".join(texts)
        return combined[:max_combined] if combined else ""

    # ── Private: multi-angle queries ──────────────────────────────────────────

    def _get_research_angles(self, topic: str, depth: int) -> List[str]:
        """Return additional search angles based on depth."""
        base_angles = [
            f"{topic} key concepts and overview",
            f"{topic} latest developments and trends",
            f"{topic} applications and use cases",
        ]
        deep_angles = [
            f"{topic} challenges and limitations",
            f"{topic} history and evolution",
        ]
        exhaustive_angles = [
            f"{topic} future outlook and predictions",
            f"{topic} expert opinions and research papers",
            f"{topic} statistics and data",
            f"{topic} case studies",
        ]
        if depth == 3:
            return base_angles[:2]
        elif depth == 4:
            return base_angles + deep_angles[:1]
        else:  # depth 5
            return base_angles + deep_angles + exhaustive_angles[:2]

    # ── Private: report writer (depth-aware) ──────────────────────────────────

    async def _write_report(
        self,
        topic: str,
        contexts: List[Dict],
        insights: List[str],
        depth: int = 2,
    ) -> str:
        depth = max(1, min(depth, 5))
        ctx_count  = _d(_CTX_COUNT, depth)
        ctx_chars  = _d(_CTX_CHARS, depth)
        max_tokens = _d(_REPORT_TOKENS, depth)

        ctx_text = "\n\n".join(
            f"[{i+1}] {c.get('text', '')[:ctx_chars]}"
            for i, c in enumerate(contexts[:ctx_count])
        )
        ins_text = "\n".join(f"- {i}" for i in insights)

        # Depth-aware report structure instructions
        structure_map = {
            1: (
                "Write a concise research summary (2-3 paragraphs).\n"
                "Cover: What it is, Why it matters, Key takeaway."
            ),
            2: (
                "Write a structured research report with these sections:\n"
                "## Executive Summary\n## Key Findings\n## Analysis\n## Conclusions"
            ),
            3: (
                "Write a detailed research report with these sections:\n"
                "## Executive Summary\n## Background & Context\n## Key Findings\n"
                "## In-Depth Analysis\n## Sub-topic Breakdown\n## Conclusions & Implications\n\n"
                "Be thorough. Use bullet points where appropriate. Cite source numbers [1], [2], etc."
            ),
            4: (
                "Write a comprehensive research report with these sections:\n"
                "## Executive Summary\n## Background & Context\n## Key Findings\n"
                "## In-Depth Analysis\n## Multiple Perspectives & Counter-Arguments\n"
                "## Practical Applications\n## Limitations & Gaps\n## Conclusions & Recommendations\n\n"
                "Be thorough and nuanced. Cite source numbers [1], [2] etc. throughout. "
                "Cover multiple viewpoints. Minimum 600 words."
            ),
            5: (
                "Write an exhaustive, academic-quality research report with these sections:\n"
                "## Abstract\n## 1. Introduction\n## 2. Background & Historical Context\n"
                "## 3. Current State of Knowledge\n## 4. Key Findings & Evidence\n"
                "## 5. Critical Analysis\n## 6. Multiple Perspectives & Debates\n"
                "## 7. Practical Applications & Case Studies\n## 8. Challenges & Limitations\n"
                "## 9. Future Directions\n## 10. Conclusions\n\n"
                "This is an exhaustive report. Be comprehensive, precise, and academic in tone. "
                "Cite source numbers [1], [2] etc. extensively. Minimum 1000 words. "
                "Cover the topic from all angles."
            ),
        }

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a senior research analyst producing high-quality research reports. "
                    "You are thorough, precise, and evidence-based. "
                    "You always cite your sources using [number] notation."
                )
            },
            {
                "role": "user",
                "content": (
                    f"Research Topic: {topic}\n\n"
                    f"Sources:\n{ctx_text}\n\n"
                    f"Key Insights:\n{ins_text}\n\n"
                    f"{structure_map[depth]}"
                )
            }
        ]

        try:
            from utils.llm_client import chat_complete
            return await chat_complete(messages, temperature=0.4, max_tokens=max_tokens)
        except Exception as e:
            return f"Report generation failed: {e}"


agent_orchestrator = AgentOrchestrator()