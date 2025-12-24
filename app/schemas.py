from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, description="The user query to process")
    force_refresh: bool = Field(default=False, description="Bypass cache and force LLM call")

    class Config:
        json_schema_extra = {
            "example": {
                "query": "What's the weather like in New York today?",
                "force_refresh": False
            }
        }


class QueryMetadata(BaseModel):
    source: Literal["cache", "llm"] = Field(..., description="Whether response came from cache or LLM")
    similarity_score: Optional[float] = Field(None, description="Similarity score if from cache")
    cache_age_seconds: Optional[int] = Field(None, description="Age of cached entry in seconds")
    embedding_time_ms: Optional[float] = Field(None, description="Time taken to generate embedding")
    llm_time_ms: Optional[float] = Field(None, description="Time taken for LLM call if applicable")


class QueryResponse(BaseModel):
    response: str = Field(..., description="The response to the query")
    metadata: QueryMetadata = Field(..., description="Metadata about the response")

    class Config:
        json_schema_extra = {
            "example": {
                "response": "The weather in New York today is sunny with a high of 75°F.",
                "metadata": {
                    "source": "cache",
                    "similarity_score": 0.92,
                    "cache_age_seconds": 120,
                    "embedding_time_ms": 45.2
                }
            }
        }


class CacheStats(BaseModel):
    total_requests: int
    cache_hits: int
    cache_misses: int
    llm_calls: int
    cache_hit_rate: float
    avg_similarity_score: float
    total_cache_entries: int


class HealthResponse(BaseModel):
    status: str
    postgres_connected: bool
    qdrant_connected: bool
    timestamp: datetime
