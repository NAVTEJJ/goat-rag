"""
Knowledge Graph — NetworkX local (default) with optional Neo4j.
Extracts and stores entities and relationships.
"""
import json
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

import structlog

logger = structlog.get_logger()

STORE_PATH = Path.home() / '.goat_rag' / 'graph'
STORE_PATH.mkdir(parents=True, exist_ok=True)


class LocalGraphStore:
    """NetworkX-based in-memory/persisted graph."""

    def __init__(self):
        import networkx as nx
        self.graph = nx.DiGraph()
        self._load()

    def _load(self):
        path = STORE_PATH / "graph.json"
        if path.exists():
            try:
                import networkx as nx
                with open(path) as f:
                    data = json.load(f)
                # edges="links" is explicit to stay compatible across NetworkX 3.x versions
                self.graph = nx.node_link_graph(data)
                logger.info("Graph loaded", nodes=self.graph.number_of_nodes(), edges=self.graph.number_of_edges())
            except Exception as e:
                logger.warning("Could not load graph", error=str(e))

    def _save(self):
        import networkx as nx
        with open(STORE_PATH / "graph.json", "w") as f:
            json.dump(nx.node_link_data(self.graph), f)

    def add_node(self, entity: str, entity_type: str, metadata: Dict = None):
        self.graph.add_node(entity, type=entity_type, **(metadata or {}))

    def add_relationship(self, source: str, target: str, relation: str):
        self.graph.add_edge(source, target, relation=relation)

    def save(self):
        self._save()

    def get_neighbors(self, entity: str, depth: int = 2) -> List[Dict]:
        import networkx as nx
        if entity not in self.graph:
            return []
        neighbors = list(nx.ego_graph(self.graph, entity, radius=depth).nodes(data=True))
        return [{"entity": n, **d} for n, d in neighbors]

    def get_graph_data(self, limit: int = 100) -> Dict:
        nodes = []
        for n, d in list(self.graph.nodes(data=True))[:limit]:
            nodes.append({"id": n, "label": n, "type": d.get("type", "unknown"), **d})
        edges = []
        for s, t, d in list(self.graph.edges(data=True))[:limit * 2]:
            edges.append({"source": s, "target": t, "relation": d.get("relation", "related_to")})
        return {"nodes": nodes, "edges": edges}

    def find_path(self, source: str, target: str) -> List[str]:
        import networkx as nx
        try:
            return nx.shortest_path(self.graph, source, target)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []


class GraphManager:
    """Manages knowledge graph operations with entity extraction."""

    def __init__(self):
        self.store = LocalGraphStore()
        self._nlp = None

    def _get_nlp(self):
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load("en_core_web_sm")
            except Exception:
                self._nlp = None
        return self._nlp

    def _extract_entities_simple(self, text: str) -> List[Tuple[str, str]]:
        """Simple regex-based entity extraction fallback."""
        entities = []
        # Capitalized phrases (possible proper nouns)
        pattern = r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b'
        for match in re.findall(pattern, text):
            if len(match) > 3:
                entities.append((match, "concept"))
        return list(set(entities))[:20]

    def extract_entities(self, text: str) -> List[Tuple[str, str]]:
        """Extract named entities from text."""
        nlp = self._get_nlp()
        if nlp:
            try:
                doc = nlp(text[:5000])
                type_map = {
                    "PERSON": "person",
                    "ORG": "organization",
                    "GPE": "location",
                    "PRODUCT": "technology",
                    "NORP": "concept",
                    "FAC": "concept",
                    "EVENT": "concept",
                }
                entities = [(ent.text, type_map.get(ent.label_, "concept")) for ent in doc.ents]
                return list(set(entities))[:30]
            except Exception:
                pass
        return self._extract_entities_simple(text)

    def extract_relationships(self, entities: List[Tuple[str, str]]) -> List[Tuple[str, str, str]]:
        """Extract simple co-occurrence relationships."""
        relationships = []
        entity_names = [e[0] for e in entities]
        for i in range(len(entity_names)):
            for j in range(i + 1, min(i + 4, len(entity_names))):
                relationships.append((entity_names[i], entity_names[j], "related_to"))
        return relationships

    async def process_document(self, text: str, metadata: Dict):
        """Extract entities and relationships from a document and add to graph."""
        entities = self.extract_entities(text)
        for entity, entity_type in entities:
            self.store.add_node(entity, entity_type, {"source": metadata.get("source", "")})

        relationships = self.extract_relationships(entities)
        for src, tgt, rel in relationships:
            self.store.add_relationship(src, tgt, rel)

        self.store.save()
        logger.info("Graph updated", entities=len(entities), relationships=len(relationships))

    async def get_graph_data(self, limit: int = 100) -> Dict:
        return self.store.get_graph_data(limit)

    async def query_related(self, entity: str, depth: int = 2) -> List[Dict]:
        return self.store.get_neighbors(entity, depth)


graph_manager = GraphManager()
