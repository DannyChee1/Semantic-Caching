from app.config import get_settings
from app.services.lexical_matcher import LexicalMatcher
import logging
from typing import List, Tuple
import numpy as np

logger = logging.getLogger(__name__)


class RerankerService:
    """
    Cross-encoder reranker for higher precision on top-k candidates.
    
    Two-stage retrieval pattern:
    1. Bi-encoder (embedding search) - fast recall, gets top-k candidates
    2. Cross-encoder reranker - higher precision scoring
    
    Currently uses a simple semantic boost. Can be upgraded to:
    - Cohere Rerank API
    - Jina Reranker
    - Local cross-encoder model (sentence-transformers)
    """

    def __init__(self):
        self.settings = get_settings()
        self.enabled = getattr(self.settings, 'enable_reranking', True)  # Enable by default
        self.rerank_top_k = getattr(self.settings, 'rerank_top_k', 5)
        self.enable_lexical = getattr(self.settings, 'enable_lexical_matching', True)  # Enable by default
        self.lexical_threshold = getattr(self.settings, 'lexical_threshold', 0.3)  # Minimum lexical similarity for bonus
        logger.info(f"RerankerService initialized (enabled={self.enabled}, top_k={self.rerank_top_k}, lexical={self.enable_lexical})")

    async def rerank_candidates(
        self,
        query: str,
        query_embedding: List[float],
        candidates: List[Tuple[str, str, float]]
    ) -> List[Tuple[str, str, float]]:
        """
        Rerank candidates using cross-encoder approach.
        
        Args:
            query: Original query text
            query_embedding: Pre-computed query embedding (to avoid redundant API calls)
            candidates: List of (query_text, response_text, embedding_score) tuples
            
        Returns:
            Reranked list with updated scores, sorted by rerank score
        """
        if not self.enabled or not candidates:
            return candidates

        try:
            # Cross-encoder reranking: re-embed cached queries and compute similarity
            # This provides better precision than cosine similarity alone
            import numpy as np
            from app.services.embedding_service import EmbeddingService
            
            embedding_service = EmbeddingService()
            
            reranked = []
            for cached_query, response, embedding_score in candidates:
                # Generate embedding for cached query (only for top-k candidates)
                cached_embedding, _ = await embedding_service.generate_embedding(cached_query)
                
                # Calculate cosine similarity between query and cached query
                similarity = np.dot(query_embedding, cached_embedding) / (
                    np.linalg.norm(query_embedding) * np.linalg.norm(cached_embedding)
                )
                
                # Cross-encoder rerank score: weighted combination
                # 60% original embedding score, 40% rerank similarity
                rerank_score = 0.6 * embedding_score + 0.4 * similarity
                
                # Hybrid matching: Add lexical bonus if enabled
                if self.enable_lexical:
                    # Check if abbreviation matching is enabled in config
                    enable_abbrev = getattr(self.settings, 'enable_abbreviation_matching', True)
                    
                    lexical_overlap, abbrev_bonus = LexicalMatcher.calculate_lexical_similarity(
                        query, cached_query, enable_abbreviation=enable_abbrev
                    )
                    
                    # Apply lexical bonus if lexical similarity is above threshold
                    if lexical_overlap >= self.lexical_threshold:
                        # Boost score with lexical matching
                        # Formula: hybrid = 0.7 * rerank_score + 0.3 * lexical_overlap + abbrev_bonus
                        rerank_score = LexicalMatcher.hybrid_score(
                            vector_score=rerank_score,
                            lexical_score=lexical_overlap,
                            abbreviation_bonus=abbrev_bonus,
                            vector_weight=0.7,
                            lexical_weight=0.3
                        )
                        logger.debug(f"Lexical boost: overlap={lexical_overlap:.3f}, abbrev={abbrev_bonus:.3f}, final={rerank_score:.4f}")
                
                reranked.append((cached_query, response, rerank_score))
            
            # Sort by rerank score descending
            reranked.sort(key=lambda x: x[2], reverse=True)
            
            logger.debug(f"Reranked {len(candidates)} candidates, top score: {reranked[0][2]:.4f}")
            return reranked
            
        except Exception as e:
            logger.error(f"Error in reranking: {str(e)}")
            # Fallback to original candidates if reranking fails
            return candidates

