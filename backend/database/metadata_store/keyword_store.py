"""
Keyword search — BM25 local (default) with optional Elasticsearch.
"""
import json
import re
from pathlib import Path
from typing import List, Dict, Any

import structlog

logger = structlog.get_logger()

STORE_PATH = Path.home() / '.goat_rag' / 'bm25'
STORE_PATH.mkdir(parents=True, exist_ok=True)


class BM25KeywordStore:
    """BM25-based local keyword search."""

    def __init__(self):
        self.documents: List[Dict] = []
        self._bm25 = None
        self._load()

    def _tokenize(self, text: str) -> List[str]:
        return re.findall(r'\w+', text.lower())

    def _load(self):
        path = STORE_PATH / "docs.json"
        if path.exists():
            try:
                with open(path) as f:
                    self.documents = json.load(f)
                self._rebuild()
                logger.info("BM25 store loaded", docs=len(self.documents))
            except Exception as e:
                logger.warning("Could not load BM25 store", error=str(e))

    def _rebuild(self):
        if not self.documents:
            return
        from rank_bm25 import BM25Okapi
        corpus = [self._tokenize(d.get("text", "")) for d in self.documents]
        self._bm25 = BM25Okapi(corpus)

    def _save(self):
        with open(STORE_PATH / "docs.json", "w") as f:
            json.dump(self.documents, f)

    def index_documents(self, docs: List[Dict]) -> bool:
        self.documents.extend(docs)
        self._rebuild()
        self._save()
        return True

    def delete_by_doc_id(self, doc_id: str) -> int:
        before = len(self.documents)
        self.documents = [d for d in self.documents if d.get("document_id") != doc_id]
        removed = before - len(self.documents)
        if removed > 0:
            self._rebuild()
            self._save()
            logger.info("BM25 docs removed", doc_id=doc_id[:8], removed=removed)
        return removed

    def purge_stale(self, valid_doc_ids: set) -> int:
        before = len(self.documents)
        self.documents = [d for d in self.documents if d.get("document_id") in valid_doc_ids]
        removed = before - len(self.documents)
        if removed > 0:
            self._rebuild()
            self._save()
            logger.info("BM25 purged stale docs", removed=removed)
        return removed

    def search(self, query: str, top_k: int = 5, source_filter: List[str] = None) -> List[Dict]:
        if not self.documents or self._bm25 is None:
            return []
        tokens = self._tokenize(query)
        scores = self._bm25.get_scores(tokens)
        # When filtering, rank all then filter; otherwise just top_k
        fetch_k = len(scores) if source_filter else top_k * 2
        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:fetch_k]
        results = []
        for idx in top_indices:
            if scores[idx] > 0:
                doc = self.documents[idx]
                if source_filter:
                    src = doc.get("source", "")
                    doc_id = doc.get("document_id", "")
                    if not any(f in src or f in doc_id for f in source_filter):
                        continue
                result = dict(doc)
                result["score"] = float(scores[idx])
                result["search_type"] = "keyword"
                results.append(result)
                if len(results) >= top_k:
                    break
        return results


class ElasticsearchStore:
    """Elasticsearch keyword search."""

    def __init__(self):
        from elasticsearch import Elasticsearch
        from utils.config import settings
        self.es = Elasticsearch(settings.ELASTICSEARCH_URL)
        self.index_name = "goat-rag"
        if not self.es.indices.exists(index=self.index_name):
            self.es.indices.create(index=self.index_name, body={
                "mappings": {"properties": {"text": {"type": "text"}, "document_id": {"type": "keyword"}}}
            })

    def index_documents(self, docs: List[Dict]) -> bool:
        from elasticsearch.helpers import bulk
        actions = [{"_index": self.index_name, "_source": d} for d in docs]
        bulk(self.es, actions)
        return True

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        resp = self.es.search(index=self.index_name, body={
            "query": {"multi_match": {"query": query, "fields": ["text", "topic", "entities"]}},
            "size": top_k,
        })
        return [{"score": h["_score"], **h["_source"], "search_type": "keyword"} for h in resp["hits"]["hits"]]


def get_keyword_store():
    from utils.config import settings
    if settings.ELASTICSEARCH_URL and settings.ELASTICSEARCH_URL != "http://localhost:9200":
        try:
            return ElasticsearchStore()
        except Exception as e:
            logger.warning("Elasticsearch failed, using BM25", error=str(e))
    return BM25KeywordStore()


_store = None


def keyword_store():
    global _store
    if _store is None:
        _store = get_keyword_store()
    return _store
