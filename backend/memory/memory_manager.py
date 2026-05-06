"""
Memory System — Short-term (conversation) + Long-term (user interests).
"""
import json
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime, timezone

import structlog

logger = structlog.get_logger()

STORE_PATH = Path.home() / '.goat_rag' / 'memory'
STORE_PATH.mkdir(parents=True, exist_ok=True)


class MemoryManager:
    """Manages conversation and long-term memory."""

    def __init__(self):
        # Short-term: session_id → list of turns
        self._sessions: Dict[str, List[Dict]] = defaultdict(list)
        # Long-term: session_id → metadata
        self._long_term: Dict[str, Dict] = {}
        self._load()

    def _load(self):
        path = STORE_PATH / "memory.json"
        if path.exists():
            try:
                with open(path) as f:
                    data = json.load(f)
                self._sessions = defaultdict(list, data.get("sessions", {}))
                self._long_term = data.get("long_term", {})
            except Exception:
                pass

    def _save(self):
        with open(STORE_PATH / "memory.json", "w") as f:
            json.dump({
                "sessions": dict(self._sessions),
                "long_term": self._long_term
            }, f)

    async def add_turn(self, session_id: str, query: str, answer: str):
        """Add a conversation turn to short-term memory."""
        turn = {
            "query": query,
            "answer": answer,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._sessions[session_id].append(turn)

        # Keep last 20 turns per session
        if len(self._sessions[session_id]) > 20:
            self._sessions[session_id] = self._sessions[session_id][-20:]

        # Update long-term interests
        self._update_long_term(session_id, query)
        self._save()

    def _update_long_term(self, session_id: str, query: str):
        if session_id not in self._long_term:
            self._long_term[session_id] = {"queries": [], "topics": []}
        self._long_term[session_id]["queries"].append(query[:200])
        # Keep last 100 queries
        self._long_term[session_id]["queries"] = self._long_term[session_id]["queries"][-100:]

    async def get_history(self, session_id: str) -> List[Dict]:
        """Get conversation history for a session."""
        return self._sessions.get(session_id, [])

    async def get_long_term(self, session_id: str) -> Dict:
        """Get long-term memory for a session."""
        return self._long_term.get(session_id, {})

    async def clear_session(self, session_id: str):
        """Clear short-term memory for a session."""
        self._sessions.pop(session_id, None)
        self._save()


memory_manager = MemoryManager()
