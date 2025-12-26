from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance, VectorParams, PointStruct,
    ScalarQuantization, ScalarQuantizationConfig, ScalarType
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, text
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
import logging
import uuid

from app.config import get_settings
from app.models import CacheEntry
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.services.reranker_service import RerankerService
from app.services.lexical_matcher import LexicalMatcher

logger = logging.getLogger(__name__)


class CacheService:
    """Main service for semantic caching logic"""

    def __init__(self):
        self.settings = get_settings()
        self.embedding_service = EmbeddingService()
        self.llm_service = LLMService()
        self.reranker_service = RerankerService()
        self.qdrant_client = None
        self.collection_name = self.settings.qdrant_collection_name
        logger.info("CacheService initialized")

    async def initialize(self):
        """Initialize Qdrant client and create collection if needed"""
        try:
            self.qdrant_client = AsyncQdrantClient(
                url=self.settings.qdrant_url,
                timeout=30,
                prefer_grpc=True
            )

            # Check if collection exists, create if not
            collections = await self.qdrant_client.get_collections()
            collection_exists = any(
                col.name == self.collection_name
                for col in collections.collections
            )

            if not collection_exists:
                embedding_dim = await self.embedding_service.get_embedding_dimension()
                
                # Configure quantization if enabled
                quantization_config = None
                if self.settings.enable_quantization:
                    quantization_config = ScalarQuantization(
                        scalar=ScalarQuantizationConfig(
                            type=ScalarType.INT8,
                            quantile=0.99,  # Exclude 1% of extreme values for better accuracy
                            always_ram=self.settings.quantization_always_ram
                        )
                    )
                    logger.info("Quantization enabled: INT8 scalar quantization")
                
                await self.qdrant_client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=embedding_dim,
                        distance=Distance.COSINE
                    ),
                    quantization_config=quantization_config
                )
                logger.info(f"Created Qdrant collection: {self.collection_name}")
            else:
                logger.info(f"Qdrant collection already exists: {self.collection_name}")
                
                # Check if quantization needs to be added to existing collection
                if self.settings.enable_quantization:
                    try:
                        collection_info = await self.qdrant_client.get_collection(self.collection_name)
                        has_quantization = collection_info.config.params.quantization_config is not None
                        
                        if not has_quantization:
                            logger.warning("Collection exists without quantization. Adding quantization config...")
                            quantization_config = ScalarQuantization(
                                scalar=ScalarQuantizationConfig(
                                    type=ScalarType.INT8,
                                    quantile=0.99,
                                    always_ram=self.settings.quantization_always_ram
                                )
                            )
                            await self.qdrant_client.update_collection(
                                collection_name=self.collection_name,
                                quantization_config=quantization_config
                            )
                            logger.info("Quantization added to existing collection. Vectors will be quantized on next index update.")
                    except Exception as e:
                        logger.warning(f"Could not check/update quantization config: {str(e)}")

        except Exception as e:
            logger.error(f"Error initializing Qdrant: {str(e)}")
            raise

    async def search_similar_query(
        self,
        query: str,
        query_embedding: list[float],
        db: AsyncSession
    ) -> Optional[Tuple[CacheEntry, float]]:
        """
        Search for similar queries in vector store using two-stage retrieval.

        Stage 1: Fast bi-encoder search (when reranking enabled, use lower threshold)
        Stage 2: Cross-encoder reranking for higher precision (optional)

        Args:
            query: Original query text
            query_embedding: Embedding vector of the query
            db: Database session

        Returns:
            Tuple of (CacheEntry, similarity_score) if found, None otherwise
        """
        try:
            # Determine search strategy based on whether reranking is enabled
            reranking_enabled = self.reranker_service.enabled

            if reranking_enabled:
                # Two-stage retrieval: use lower threshold to get more candidates for reranking
                # Lower threshold (0.55) catches abbreviations that embeddings don't recognize well
                search_threshold = max(0.55, self.settings.similarity_threshold - 0.25)
                search_limit = self.reranker_service.rerank_top_k
            else:
                # Single-stage: use configured threshold directly
                search_threshold = self.settings.similarity_threshold
                search_limit = 5  # Still get a few in case of borderline matches

            logger.info(f"Searching with threshold={search_threshold:.2f}, limit={search_limit}, reranking={reranking_enabled}")

            search_results = await self.qdrant_client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                limit=search_limit,
                score_threshold=search_threshold
            )

            if search_results:
                logger.info(f"Qdrant search returned {len(search_results)} results, top score: {search_results[0].score:.4f}")
            else:
                logger.info("No results above threshold in Qdrant")
                return None

            # Fetch all vector IDs from search results
            vector_ids = [str(result.id) for result in search_results]
            
            # Fetch all matching entries from PostgreSQL at once
            now = datetime.now(timezone.utc)
            stmt = select(CacheEntry).where(
                CacheEntry.vector_id.in_(vector_ids),
                CacheEntry.expires_at > now  # Filter expired entries in query
            ).order_by(CacheEntry.created_at.desc())  # Prefer newer entries
            
            db_result = await db.execute(stmt)
            valid_entries = db_result.scalars().all()

            if not valid_entries:
                logger.debug("No non-expired cache entries found")
                return None

            # Create mapping of vector_id -> (cache_entry, embedding_score)
            entry_map = {entry.vector_id: entry for entry in valid_entries}
            candidates = []
            for result in search_results:
                vector_id = str(result.id)
                if vector_id in entry_map:
                    cache_entry = entry_map[vector_id]
                    candidates.append((cache_entry, result.score))

            if not candidates:
                logger.debug("No valid cache entries found in search results")
                return None

            # Stage 2: Reranking (higher precision)
            # Rerank top candidates if enabled (including single candidate case)
            if self.reranker_service.enabled and len(candidates) >= 1:
                logger.info(f"Reranking {len(candidates)} candidates...")
                rerank_candidates = [
                    (entry.query_text, entry.response_text, score)
                    for entry, score in candidates[:self.reranker_service.rerank_top_k]
                ]
                reranked = await self.reranker_service.rerank_candidates(query, query_embedding, rerank_candidates)

                # Log reranked scores
                for cached_query, response, rerank_score in reranked:
                    logger.info(f"Reranked: '{cached_query[:40]}...' -> score={rerank_score:.4f} (threshold={self.settings.similarity_threshold})")

                # Use reranked scores - no fallback to raw embedding scores
                for cached_query, response, rerank_score in reranked:
                    if rerank_score >= self.settings.similarity_threshold:
                        # Find corresponding cache entry
                        for entry, _ in candidates:
                            if entry.query_text == cached_query:
                                entry.access_count += 1
                                entry.last_accessed_at = now
                                await db.commit()
                                logger.info(f"CACHE HIT after reranking: score={rerank_score:.4f}")
                                return entry, rerank_score

                logger.info("No candidates passed reranking threshold")
                return None  # Don't fallback - trust the reranker's decision

            # Only use raw embedding scores if reranking is disabled
            for cache_entry, similarity_score in candidates:
                if similarity_score >= self.settings.similarity_threshold:
                    logger.debug(f"Found similar query with score: {similarity_score:.4f}, vector_id: {cache_entry.vector_id}")

                    # Update access metrics
                    cache_entry.access_count += 1
                    cache_entry.last_accessed_at = now
                    await db.commit()

                    return cache_entry, similarity_score

            logger.debug("No valid cache entries found above final threshold")
            return None

        except Exception as e:
            logger.error(f"Error searching similar queries: {str(e)}")
            return None

    async def store_cache_entry(
        self,
        query: str,
        response: str,
        query_embedding: list[float],
        is_time_sensitive: bool,
        db: AsyncSession
    ) -> str:
        """
        Store a new cache entry in both Qdrant and PostgreSQL

        Returns:
            vector_id of the stored entry
        """
        vector_id = str(uuid.uuid4())

        # Calculate expiration time
        ttl_seconds = (
            self.settings.time_sensitive_ttl_seconds
            if is_time_sensitive
            else self.settings.cache_ttl_seconds
        )
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)

        try:
            # Store in Qdrant
            point = PointStruct(
                id=vector_id,
                vector=query_embedding,
                payload={
                    "query": query[:1000],  # Truncate for storage
                    "is_time_sensitive": is_time_sensitive,
                    "created_at": datetime.now(timezone.utc).isoformat()
                }
            )

            await self.qdrant_client.upsert(
                collection_name=self.collection_name,
                points=[point],
                wait=True  # Wait for indexing to complete
            )
            logger.debug(f"Vector stored in Qdrant, vector_id: {vector_id}")

            # Store in PostgreSQL
            cache_entry = CacheEntry(
                query_text=query,
                response_text=response,
                vector_id=vector_id,
                is_time_sensitive=is_time_sensitive,
                expires_at=expires_at,
                created_at=datetime.now(timezone.utc),
                last_accessed_at=datetime.now(timezone.utc)
            )

            db.add(cache_entry)
            await db.commit()

            logger.info(f"Stored cache entry with vector_id: {vector_id}, expires_at: {expires_at}")
            return vector_id

        except Exception as e:
            logger.error(f"Error storing cache entry: {str(e)}")
            await db.rollback()
            raise

    async def process_query(
        self,
        query: str,
        force_refresh: bool,
        db: AsyncSession
    ) -> dict:
        """
        Main method to process a query with semantic caching

        Returns:
            Dictionary with response and metadata
        """
        # Expand abbreviations for better embedding similarity
        # "What is ML?" -> "What is ML (machine learning)?"
        expanded_query = LexicalMatcher.expand_abbreviations(query)
        if expanded_query != query:
            logger.info(f"Query expanded: '{query}' -> '{expanded_query}'")

        # Generate embedding from expanded query
        query_embedding, embedding_time = await self.embedding_service.generate_embedding(expanded_query)

        cache_entry = None
        similarity_score = None

        # Search for similar query if not forcing refresh
        if not force_refresh:
            logger.debug(f"Searching cache for query: {query[:50]}...")
            result = await self.search_similar_query(query, query_embedding, db)
            if result:
                logger.info(f"Cache hit found! Similarity score: {result[1]:.4f}")
            else:
                logger.debug("No cache hit found")
            if result:
                cache_entry, similarity_score = result

        # Cache hit
        if cache_entry:
            cache_age = (datetime.now(timezone.utc) - cache_entry.created_at).total_seconds()

            # Update statistics
            await db.execute(
                text("SELECT update_cache_statistics(:is_hit, :score)"),
                {"is_hit": True, "score": similarity_score}
            )
            await db.commit()

            return {
                "response": cache_entry.response_text,
                "metadata": {
                    "source": "cache",
                    "similarity_score": round(similarity_score, 4),
                    "cache_age_seconds": int(cache_age),
                    "embedding_time_ms": round(embedding_time, 2)
                }
            }

        # Cache miss - call LLM
        response_text, llm_time, is_time_sensitive = await self.llm_service.get_completion(query)

        # Store in cache
        await self.store_cache_entry(
            query=query,
            response=response_text,
            query_embedding=query_embedding,
            is_time_sensitive=is_time_sensitive,
            db=db
        )

        # Update statistics
        await db.execute(
            text("SELECT update_cache_statistics(:is_hit, :score)"),
            {"is_hit": False, "score": None}
        )
        await db.commit()

        return {
            "response": response_text,
            "metadata": {
                "source": "llm",
                "similarity_score": None,
                "cache_age_seconds": None,
                "embedding_time_ms": round(embedding_time, 2),
                "llm_time_ms": round(llm_time, 2)
            }
        }

    async def cleanup_expired_entries(self, db: AsyncSession) -> int:
        """
        Clean up expired cache entries from both PostgreSQL and Qdrant

        Returns:
            Number of entries deleted
        """
        try:
            # Get expired entries
            now = datetime.now(timezone.utc)
            stmt = select(CacheEntry).where(
                CacheEntry.expires_at < now
            )
            result = await db.execute(stmt)
            expired_entries = result.scalars().all()

            if not expired_entries:
                return 0

            # Delete from Qdrant
            vector_ids = [entry.vector_id for entry in expired_entries]
            await self.qdrant_client.delete(
                collection_name=self.collection_name,
                points_selector=vector_ids
            )

            # Delete from PostgreSQL
            delete_stmt = delete(CacheEntry).where(
                CacheEntry.expires_at < now
            )
            await db.execute(delete_stmt)
            await db.commit()

            count = len(expired_entries)
            logger.info(f"Cleaned up {count} expired cache entries")
            return count

        except Exception as e:
            logger.error(f"Error during cleanup: {str(e)}")
            await db.rollback()
            return 0

    async def get_cache_stats(self, db: AsyncSession) -> dict:
        """Get current cache statistics"""
        try:
            # Get today's stats
            today = datetime.now(timezone.utc).date()
            stmt = text("""
                SELECT
                    total_requests,
                    cache_hits,
                    cache_misses,
                    llm_calls,
                    avg_similarity_score
                FROM cache_statistics
                WHERE date = :today
            """)
            result = await db.execute(stmt, {"today": today})
            row = result.fetchone()

            # Get total cache entries
            count_stmt = select(func.count()).select_from(CacheEntry)
            count_result = await db.execute(count_stmt)
            total_entries = count_result.scalar()

            if row:
                total_requests = row[0]
                cache_hits = row[1]
                cache_misses = row[2]
                llm_calls = row[3]
                avg_similarity = row[4]

                cache_hit_rate = (cache_hits / total_requests * 100) if total_requests > 0 else 0.0
            else:
                total_requests = cache_hits = cache_misses = llm_calls = 0
                avg_similarity = cache_hit_rate = 0.0

            return {
                "total_requests": total_requests,
                "cache_hits": cache_hits,
                "cache_misses": cache_misses,
                "llm_calls": llm_calls,
                "cache_hit_rate": round(cache_hit_rate, 2),
                "avg_similarity_score": round(avg_similarity, 4),
                "total_cache_entries": total_entries
            }

        except Exception as e:
            logger.error(f"Error getting cache stats: {str(e)}")
            return {
                "total_requests": 0,
                "cache_hits": 0,
                "cache_misses": 0,
                "llm_calls": 0,
                "cache_hit_rate": 0.0,
                "avg_similarity_score": 0.0,
                "total_cache_entries": 0
            }
