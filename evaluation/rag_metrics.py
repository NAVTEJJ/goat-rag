"""
RAG Evaluation Framework
Metrics: retrieval precision/recall, answer faithfulness, citation accuracy, latency
"""
import asyncio
import time
import json
from typing import List, Dict, Tuple
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


def compute_token_overlap(pred: str, gold: str) -> float:
    pred_tokens = set(pred.lower().split())
    gold_tokens = set(gold.lower().split())
    if not gold_tokens:
        return 0.0
    return len(pred_tokens & gold_tokens) / len(gold_tokens)


def retrieval_precision(retrieved: List[str], relevant: List[str]) -> float:
    if not retrieved:
        return 0.0
    hits = sum(1 for r in retrieved if any(rel.lower() in r.lower() for rel in relevant))
    return hits / len(retrieved)


def retrieval_recall(retrieved: List[str], relevant: List[str]) -> float:
    if not relevant:
        return 0.0
    hits = sum(1 for rel in relevant if any(rel.lower() in r.lower() for r in retrieved))
    return hits / len(relevant)


def answer_faithfulness(answer: str, contexts: List[str]) -> float:
    """Measure how grounded the answer is in the context."""
    if not contexts:
        return 0.0
    context_text = " ".join(contexts)
    return compute_token_overlap(answer, context_text)


def citation_accuracy(answer: str, sources: List[Dict]) -> float:
    """Check if citations in the answer correspond to real sources."""
    import re
    cited = re.findall(r'\[(\d+)\]', answer)
    if not cited:
        return 0.0
    valid = sum(1 for c in cited if int(c) <= len(sources))
    return valid / len(cited)


async def evaluate_pipeline(test_cases: List[Dict]) -> Dict:
    """Run evaluation on test cases."""
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

    from rag.pipeline import rag_pipeline
    await rag_pipeline.initialize()

    results = []
    for case in test_cases:
        start = time.time()
        result = await rag_pipeline.query(case["query"])
        latency = time.time() - start

        answer = result["answer"]
        sources = result["sources"]
        contexts_text = [s.get("excerpt", "") for s in sources]

        prec = retrieval_precision(contexts_text, case.get("relevant_docs", []))
        rec = retrieval_recall(contexts_text, case.get("relevant_docs", []))
        faith = answer_faithfulness(answer, contexts_text)
        cite_acc = citation_accuracy(answer, sources)

        results.append({
            "query": case["query"],
            "precision": prec,
            "recall": rec,
            "faithfulness": faith,
            "citation_accuracy": cite_acc,
            "latency_ms": round(latency * 1000, 2),
            "confidence": result["confidence"],
        })

    # Aggregate
    avg = lambda key: sum(r[key] for r in results) / max(len(results), 1)
    summary = {
        "num_cases": len(results),
        "avg_precision": round(avg("precision"), 3),
        "avg_recall": round(avg("recall"), 3),
        "avg_faithfulness": round(avg("faithfulness"), 3),
        "avg_citation_accuracy": round(avg("citation_accuracy"), 3),
        "avg_latency_ms": round(avg("latency_ms"), 1),
        "avg_confidence": round(avg("confidence"), 3),
        "details": results,
    }
    return summary


TEST_CASES = [
    {"query": "What is retrieval augmented generation?", "relevant_docs": ["retrieval", "augmented", "generation"]},
    {"query": "How does vector similarity search work?", "relevant_docs": ["vector", "similarity", "embedding"]},
    {"query": "Explain knowledge graphs", "relevant_docs": ["knowledge", "graph", "entity", "relationship"]},
]

if __name__ == "__main__":
    print("🧪 Running GOAT-RAG Evaluation...")
    results = asyncio.run(evaluate_pipeline(TEST_CASES))
    print(json.dumps(results, indent=2))
    print(f"\n✅ Evaluation complete. Avg faithfulness: {results['avg_faithfulness']:.1%}")
