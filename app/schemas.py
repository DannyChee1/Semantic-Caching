"""Pydantic schemas for API request/response validation."""
from pydantic import BaseModel, Field
from typing import Optional, Literal, List
from datetime import datetime


class QueryRequest(BaseModel):
    """Request body for /api/query endpoint."""
    query: str = Field(..., min_length=1, max_length=10000)
    force_refresh: bool = Field(default=False, alias="forceRefresh")

    class Config:
        populate_by_name = True


class QueryMetadata(BaseModel):
    """Metadata about query processing."""
    source: Literal["cache", "llm"]
    similarity_score: Optional[float] = None
    cache_age_seconds: Optional[int] = None
    embedding_time_ms: Optional[float] = None
    llm_time_ms: Optional[float] = None


class QueryResponse(BaseModel):
    """Response body for /api/query endpoint."""
    response: str
    metadata: QueryMetadata


class CacheStats(BaseModel):
    """Cache performance statistics."""
    total_requests: int
    cache_hits: int
    cache_misses: int
    llm_calls: int
    cache_hit_rate: float
    avg_similarity_score: float
    total_cache_entries: int


class CacheEntryInfo(BaseModel):
    """Information about a single cache entry."""
    id: int
    query_text: str
    is_time_sensitive: bool
    created_at: datetime
    expires_at: datetime
    access_count: int


class CacheEntriesResponse(BaseModel):
    """Response for listing cache entries."""
    entries: List[CacheEntryInfo]
    total: int
    page: int
    page_size: int


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    postgres_connected: bool
    qdrant_connected: bool
    timestamp: datetime


class ClearCacheResponse(BaseModel):
    """Response for cache clear operation."""
    status: str
    deleted_entries: int
    timestamp: datetime
