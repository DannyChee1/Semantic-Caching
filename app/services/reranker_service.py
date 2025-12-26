"""
Reranking service for hybrid semantic matching.

Combines vector similarity with lexical matching for improved accuracy.
"""
from typing import List, Tuple
import logging

from app.config import get_settings
from app.services.lexical_matcher import LexicalMatcher

logger = logging.getLogger(__name__)


class RerankerService:
    """
    Hybrid reranker combining vector similarity with lexical matching.

    Boosts scores when queries share keywords or abbreviations,
    helping catch paraphrases that pure vector similarity might miss.
    """

    def __init__(self):
        self.settings = get_settings()
        self.enabled = getattr(self.settings, 'enable_reranking', True)
        self.rerank_top_k = getattr(self.settings, 'rerank_top_k', 5)
        self.enable_lexical = getattr(self.settings, 'enable_lexical_matching', True)
        self.lexical_threshold = getattr(self.settings, 'lexical_threshold', 0.3)
        logger.info(f"RerankerService: enabled={self.enabled}, lexical={self.enable_lexical}")

    async def rerank_candidates(
        self,
        query: str,
        query_embedding: List[float],
        candidates: List[Tuple[str, str, float]]
    ) -> List[Tuple[str, str, float]]:
        """
        Rerank candidates by boosting scores with lexical similarity.

        Args:
            query: Original query text
            query_embedding: Pre-computed embedding (unused, kept for API compatibility)
            candidates: List of (cached_query, response, embedding_score)

        Returns:
            Reranked list sorted by boosted score
        """
        if not self.enabled or not candidates:
            return candidates

        try:
            enable_abbrev = getattr(self.settings, 'enable_abbreviation_matching', True)
            reranked = []

            for cached_query, response, embedding_score in candidates:
                rerank_score = embedding_score

                if self.enable_lexical:
                    lexical_overlap, abbrev_bonus, compatible = LexicalMatcher.calculate_lexical_similarity(
                        query, cached_query, enable_abbreviation=enable_abbrev
                    )

                    # Only boost if questions are compatible (same question type)
                    if compatible and lexical_overlap >= self.lexical_threshold:
                        rerank_score = LexicalMatcher.hybrid_score(
                            vector_score=embedding_score,
                            lexical_score=lexical_overlap,
                            abbreviation_bonus=abbrev_bonus
                        )
                    elif not compatible:
                        # Strong penalty for incompatible question types
                        # e.g., "Who invented X?" should NOT match "When was X invented?"
                        rerank_score = embedding_score * 0.85  # 15% penalty

                reranked.append((cached_query, response, rerank_score))

            reranked.sort(key=lambda x: x[2], reverse=True)
            return reranked

        except Exception as e:
            logger.error(f"Reranking error: {e}")
            return candidates
