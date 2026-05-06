"""
Sources Registry — persists metadata about every ingested document.
Tracks: name, type, size, timestamp, doc_id.
"""
import json
from pathlib import Path
from typing import List, Dict

import structlog

logger = structlog.get_logger()

STORE_PATH = Path.home() / ".goat_rag" / "sources"
STORE_PATH.mkdir(parents=True, exist_ok=True)

TYPE_ICONS: Dict[str, str] = {
    "pdf":  "📄",
    "txt":  "📝",
    "md":   "📝",
    "docx": "📋",
    "web":  "🌐",
    "text": "✏️",
    "png":  "🖼️",
    "jpg":  "🖼️",
    "jpeg": "🖼️",
    "webp": "🖼️",
    "mp3":  "🎵",
    "wav":  "🎵",
    "m4a":  "🎵",
}


class SourcesRegistry:
    def __init__(self):
        self._sources: List[Dict] = []
        self._load()

    def _load(self):
        p = STORE_PATH / "sources.json"
        if p.exists():
            try:
                with open(p) as f:
                    self._sources = json.load(f)
                logger.info("Sources registry loaded", count=len(self._sources))
            except Exception as e:
                logger.warning("Could not load sources registry", error=str(e))
                self._sources = []

    def _save(self):
        with open(STORE_PATH / "sources.json", "w") as f:
            json.dump(self._sources, f, indent=2)

    def add(self, doc_id: str, name: str, doc_type: str, size_bytes: int = 0,
            tags: list = None, summary: str = "") -> None:
        from utils.text_utils import now_iso
        entry = {
            "doc_id": doc_id,
            "name": name,
            "type": doc_type.lower(),
            "icon": TYPE_ICONS.get(doc_type.lower(), "📎"),
            "size_bytes": size_bytes,
            "timestamp": now_iso(),
            "tags": tags or [],
            "summary": summary,
        }
        self._sources.append(entry)
        self._save()
        logger.info("Source registered", name=name, type=doc_type, doc_id=doc_id[:8], tags=tags)

    def get_all_doc_ids(self) -> set:
        return {s["doc_id"] for s in self._sources}

    def delete(self, doc_id: str) -> bool:
        before = len(self._sources)
        self._sources = [s for s in self._sources if s["doc_id"] != doc_id]
        if len(self._sources) < before:
            self._save()
            logger.info("Source deleted from registry", doc_id=doc_id[:8])
            return True
        return False

    def list_all(self) -> List[Dict]:
        return list(reversed(self._sources))  # newest first

    def count(self) -> int:
        return len(self._sources)


sources_registry = SourcesRegistry()
