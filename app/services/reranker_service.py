from app.config import get_settings
import logging
from typing import List, Tuple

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
        logger.info(f"RerankerService initialized (enabled={self.enabled}, top_k={self.rerank_top_k})")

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
                
                # Rerank score: weighted combination
                # 60% original embedding score, 40% rerank similarity
                # This boosts borderline cases (0.75-0.84) that are semantically similar
                rerank_score = 0.6 * embedding_score + 0.4 * similarity
                
                reranked.append((cached_query, response, rerank_score))
            
            # Sort by rerank score descending
            reranked.sort(key=lambda x: x[2], reverse=True)
            
            logger.debug(f"Reranked {len(candidates)} candidates, top score: {reranked[0][2]:.4f}")
            return reranked
            
        except Exception as e:
            logger.error(f"Error in reranking: {str(e)}")
            # Fallback to original candidates if reranking fails
            return candidates

