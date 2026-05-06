"""
Hallucination Detection and Verification System.
Cross-references answers against source documents.
"""
from typing import List, Dict, Tuple

import structlog

logger = structlog.get_logger()


class Verifier:
    """Verifies answers against retrieved sources."""

    async def verify(self, answer: str, contexts: List[Dict], initial_confidence: float) -> Tuple[bool, float]:
        """
        Check if the answer is grounded in the provided context.
        Returns (is_verified, adjusted_confidence).
        """
        if not contexts:
            return False, max(initial_confidence - 0.2, 0.1)

        # Check for grounding
        grounding_score = self._compute_grounding(answer, contexts)
        contradiction_penalty = self._check_contradictions(answer, contexts)

        adjusted = initial_confidence * (0.5 + 0.5 * grounding_score) - contradiction_penalty
        adjusted = max(0.0, min(1.0, adjusted))

        verified = grounding_score > 0.2 and contradiction_penalty < 0.3
        logger.debug("Verification", grounding=grounding_score, contradiction=contradiction_penalty, confidence=adjusted)

        return verified, adjusted

    def _compute_grounding(self, answer: str, contexts: List[Dict]) -> float:
        """Measure overlap between answer and context (token-level)."""
        answer_words = set(answer.lower().split())
        context_text = " ".join(c.get("text", "") for c in contexts).lower()
        context_words = set(context_text.split())

        if not answer_words:
            return 0.0

        # Remove stopwords
        stopwords = {"the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "of", "and", "or", "but", "i", "you", "it", "this", "that"}
        answer_content = answer_words - stopwords
        if not answer_content:
            return 0.5

        overlap = len(answer_content & context_words)
        return min(overlap / len(answer_content), 1.0)

    def _check_contradictions(self, answer: str, contexts: List[Dict]) -> float:
        """Simple contradiction detection via negation patterns."""
        import re
        negations = re.findall(r"\b(not|no|never|cannot|isn't|aren't|doesn't|don't|won't)\b", answer.lower())
        # Heuristic: many negations in a short answer may indicate contradiction
        if len(answer.split()) < 50 and len(negations) > 3:
            return 0.15
        return 0.0

    async def cross_compare(self, claim: str, evidence_list: List[str]) -> Dict:
        """Cross-compare a claim against multiple evidence sources."""
        supporting = []
        contradicting = []
        for evidence in evidence_list:
            # Simple keyword overlap scoring
            claim_words = set(claim.lower().split())
            evidence_words = set(evidence.lower().split())
            overlap = len(claim_words & evidence_words) / max(len(claim_words), 1)
            if overlap > 0.3:
                supporting.append(evidence[:200])
            elif overlap < 0.05:
                contradicting.append(evidence[:200])

        confidence = len(supporting) / max(len(evidence_list), 1)
        return {
            "claim": claim,
            "supporting_evidence": supporting[:3],
            "contradicting_evidence": contradicting[:2],
            "confidence": round(confidence, 3),
        }


verifier = Verifier()
