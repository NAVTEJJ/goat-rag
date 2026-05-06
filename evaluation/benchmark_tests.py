"""
Benchmark Tests for GOAT-RAG
Tests all system components.
"""
import asyncio
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


async def test_ingestion():
    print("\n📥 Testing Document Ingestion...")
    from ingestion.pipeline import ingestion_pipeline
    doc_id = await ingestion_pipeline.ingest_text(
        "Artificial intelligence is transforming industries globally. "
        "Machine learning enables systems to learn from data without explicit programming. "
        "Deep learning uses neural networks with multiple layers to process complex patterns.",
        source="benchmark_test"
    )
    assert doc_id, "Ingestion failed"
    print(f"  ✅ Ingestion OK — doc_id: {doc_id}")
    return doc_id


async def test_embedding():
    print("\n🔢 Testing Embeddings...")
    from rag.embeddings import generate_embedding, batch_generate_embeddings
    emb = generate_embedding("test query")
    assert len(emb) > 0, "Empty embedding"
    batch = batch_generate_embeddings(["text one", "text two", "text three"])
    assert len(batch) == 3
    print(f"  ✅ Embeddings OK — dimension: {len(emb)}, batch: {len(batch)}")


async def test_vector_store():
    print("\n💾 Testing Vector Store...")
    from database.vector_store.store import vector_store
    from rag.embeddings import generate_embedding
    vs = vector_store()
    emb = generate_embedding("test")
    vs.store_embeddings([emb], [{"chunk_id": "test_001", "text": "test document", "source": "benchmark"}])
    results = vs.query_embeddings(emb, top_k=1)
    assert len(results) > 0
    print(f"  ✅ Vector Store OK — retrieved {len(results)} results")


async def test_keyword_search():
    print("\n🔍 Testing Keyword Search...")
    from database.metadata_store.keyword_store import keyword_store
    ks = keyword_store()
    ks.index_documents([{
        "chunk_id": "kw_001",
        "text": "artificial intelligence machine learning deep learning",
        "source": "benchmark"
    }])
    results = ks.search("machine learning", top_k=3)
    print(f"  ✅ Keyword Search OK — results: {len(results)}")


async def test_knowledge_graph():
    print("\n🕸️ Testing Knowledge Graph...")
    from knowledge_graph.graph_manager import graph_manager
    await graph_manager.process_document(
        "OpenAI developed GPT-4. Google created BERT. Microsoft uses Azure AI.",
        {"source": "benchmark"}
    )
    data = await graph_manager.get_graph_data(50)
    print(f"  ✅ Knowledge Graph OK — nodes: {len(data['nodes'])}, edges: {len(data['edges'])}")


async def test_rag_pipeline():
    print("\n🚀 Testing RAG Pipeline...")
    from rag.pipeline import rag_pipeline
    await rag_pipeline.initialize()
    start = time.time()
    result = await rag_pipeline.query("What is artificial intelligence?")
    latency = (time.time() - start) * 1000
    assert "answer" in result
    assert "sources" in result
    assert "confidence" in result
    print(f"  ✅ RAG Pipeline OK — latency: {latency:.0f}ms, confidence: {result['confidence']:.2f}")
    print(f"  Answer preview: {result['answer'][:100]}...")


async def test_agents():
    print("\n🤖 Testing Multi-Agent System...")
    from agents.orchestrator import agent_orchestrator
    result = await agent_orchestrator.run("Explain machine learning briefly")
    assert "answer" in result
    print(f"  ✅ Agents OK — reasoning steps: {len(result['reasoning_chain'])}")


async def test_memory():
    print("\n🧠 Testing Memory System...")
    from memory.memory_manager import memory_manager
    await memory_manager.add_turn("test_session", "What is AI?", "AI is artificial intelligence.")
    history = await memory_manager.get_history("test_session")
    assert len(history) > 0
    print(f"  ✅ Memory OK — turns stored: {len(history)}")


async def run_all():
    print("=" * 60)
    print("🐐 GOAT-RAG Benchmark Test Suite")
    print("=" * 60)

    tests = [
        test_ingestion,
        test_embedding,
        test_vector_store,
        test_keyword_search,
        test_knowledge_graph,
        test_rag_pipeline,
        test_memory,
    ]

    passed = 0
    failed = 0
    for test in tests:
        try:
            await test()
            passed += 1
        except Exception as e:
            print(f"  ❌ FAILED: {e}")
            failed += 1

    print("\n" + "=" * 60)
    print(f"Results: {passed} passed, {failed} failed out of {len(tests)} tests")
    print("=" * 60)

    if failed == 0:
        print("🎉 All tests passed! GOAT-RAG is operational.")
    else:
        print("⚠️  Some tests failed. Check configuration.")


if __name__ == "__main__":
    asyncio.run(run_all())
