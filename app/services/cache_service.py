from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, Range
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, func, text
from app.config import get_settings
from app.models import CacheEntry
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.services.reranker_service import RerankerService
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, List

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
                await self.qdrant_client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=VectorParams(
                        size=embedding_dim,
                        distance=Distance.COSINE
                    )
                )
                logger.info(f"Created Qdrant collection: {self.collection_name}")
            else:
                logger.info(f"Qdrant collection already exists: {self.collection_name}")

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
        Search for similar queries in vector store

        Args:
            query_embedding: Embedding vector of the query
            db: Database session

        Returns:
            Tuple of (CacheEntry, similarity_score) if found, None otherwise
        """
        try:
            # Stage 1: Bi-encoder embedding search (fast recall)
            # Use lower threshold to get more candidates for reranking
            initial_threshold = max(0.70, self.settings.similarity_threshold - 0.10)
            search_results = await self.qdrant_client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                limit=10,  # Get top-k candidates for reranking
                score_threshold=initial_threshold
            )

            if not search_results:
                # Check what the top score actually is (even if below threshold)
                search_all = await self.qdrant_client.search(
                    collection_name=self.collection_name,
                    query_vector=query_embedding,
                    limit=1,
                    score_threshold=0.0
                )
                if search_all:
                    logger.info(f"No results above threshold {initial_threshold}, top score: {search_all[0].score:.4f}")
                else:
                    logger.debug("No similar queries found in Qdrant")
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
            # Rerank top candidates if enabled
            if self.reranker_service.enabled and len(candidates) > 1:
                rerank_candidates = [
                    (entry.query_text, entry.response_text, score)
                    for entry, score in candidates[:self.reranker_service.rerank_top_k]
                ]
                reranked = await self.reranker_service.rerank_candidates(query, query_embedding, rerank_candidates)
                
                # Use reranked scores, fallback to embedding scores
                for i, (cached_query, response, rerank_score) in enumerate(reranked):
                    if rerank_score >= self.settings.similarity_threshold:
                        # Find corresponding cache entry
                        for entry, _ in candidates:
                            if entry.query_text == cached_query:
                                entry.access_count += 1
                                entry.last_accessed_at = now
                                await db.commit()
                                logger.debug(f"Cache hit after reranking: score={rerank_score:.4f}")
                                return entry, rerank_score

            # Fallback: Use embedding scores if reranking disabled or no rerank match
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
                points=[point]
            )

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
        # Generate embedding
        query_embedding, embedding_time = await self.embedding_service.generate_embedding(query)

        cache_entry = None
        similarity_score = None

        # Search for similar query if not forcing refresh
        if not force_refresh:
            result = await self.search_similar_query(query, query_embedding, db)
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
