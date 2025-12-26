"""
Semantic Cache API - Main FastAPI Application

Reduces LLM API costs by caching semantically similar queries.
"""
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text, select, delete, func
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging

from app.config import get_settings
from app.database import get_db, init_db
from app.models import CacheEntry
from app.schemas import (
    QueryRequest, QueryResponse, CacheStats, HealthResponse,
    CacheEntriesResponse, CacheEntryInfo, ClearCacheResponse
)
from app.services import CacheService
from app.utils.metrics import start_cleanup_scheduler

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()
cache_service = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown."""
    global cache_service

    logger.info("Starting application...")
    await init_db()
    cache_service = CacheService()
    await cache_service.initialize()
    start_cleanup_scheduler(cache_service)
    logger.info("Application ready")

    yield

    logger.info("Shutting down...")


app = FastAPI(
    title="Semantic Cache API",
    description="AI-powered semantic caching to reduce LLM API costs",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# === Core Endpoints ===

@app.post("/api/query", response_model=QueryResponse)
async def process_query(request: QueryRequest, db: AsyncSession = Depends(get_db)):
    """
    Process a query with semantic caching.

    Returns cached response if a semantically similar query exists,
    otherwise calls LLM and caches the result.
    """
    if not cache_service:
        raise HTTPException(status_code=503, detail="Service not ready")

    try:
        result = await cache_service.process_query(
            query=request.query,
            force_refresh=request.force_refresh,
            db=db
        )
        return QueryResponse(response=result["response"], metadata=result["metadata"])
    except Exception as e:
        logger.error(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# === Statistics Endpoints ===

@app.get("/api/stats", response_model=CacheStats)
async def get_statistics(db: AsyncSession = Depends(get_db)):
    """Get cache performance statistics for today."""
    if not cache_service:
        raise HTTPException(status_code=503, detail="Service not ready")

    stats = await cache_service.get_cache_stats(db)
    return CacheStats(**stats)


@app.get("/api/cache/entries", response_model=CacheEntriesResponse)
async def list_cache_entries(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """List cached entries with pagination."""
    offset = (page - 1) * page_size

    # Get total count
    count_result = await db.execute(select(func.count()).select_from(CacheEntry))
    total = count_result.scalar()

    # Get entries
    stmt = select(CacheEntry).order_by(CacheEntry.created_at.desc()).offset(offset).limit(page_size)
    result = await db.execute(stmt)
    entries = result.scalars().all()

    return CacheEntriesResponse(
        entries=[
            CacheEntryInfo(
                id=e.id,
                query_text=e.query_text[:200] + "..." if len(e.query_text) > 200 else e.query_text,
                is_time_sensitive=e.is_time_sensitive,
                created_at=e.created_at,
                expires_at=e.expires_at,
                access_count=e.access_count
            )
            for e in entries
        ],
        total=total,
        page=page,
        page_size=page_size
    )


# === Cache Management ===

@app.post("/api/cache/clear", response_model=ClearCacheResponse)
async def clear_cache(db: AsyncSession = Depends(get_db)):
    """Clear all cache entries."""
    if not cache_service:
        raise HTTPException(status_code=503, detail="Service not ready")

    try:
        # Get count before delete
        count_result = await db.execute(select(func.count()).select_from(CacheEntry))
        count = count_result.scalar()

        # Delete from Qdrant
        if count > 0:
            await cache_service.qdrant_client.delete_collection(cache_service.collection_name)
            await cache_service.initialize()  # Recreate collection

        # Delete from PostgreSQL
        await db.execute(delete(CacheEntry))
        await db.commit()

        return ClearCacheResponse(
            status="success",
            deleted_entries=count,
            timestamp=datetime.now(timezone.utc)
        )
    except Exception as e:
        logger.error(f"Clear cache error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/cleanup")
async def trigger_cleanup(db: AsyncSession = Depends(get_db)):
    """Manually trigger cleanup of expired entries."""
    if not cache_service:
        raise HTTPException(status_code=503, detail="Service not ready")

    deleted = await cache_service.cleanup_expired_entries(db)
    return {
        "status": "success",
        "deleted_entries": deleted,
        "timestamp": datetime.now(timezone.utc)
    }


# === Health & Info ===

@app.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint."""
    postgres_ok = False
    qdrant_ok = False

    try:
        await db.execute(text("SELECT 1"))
        postgres_ok = True
    except Exception:
        pass

    try:
        if cache_service and cache_service.qdrant_client:
            await cache_service.qdrant_client.get_collections()
            qdrant_ok = True
    except Exception:
        pass

    return HealthResponse(
        status="healthy" if (postgres_ok and qdrant_ok) else "unhealthy",
        postgres_connected=postgres_ok,
        qdrant_connected=qdrant_ok,
        timestamp=datetime.now(timezone.utc)
    )


@app.get("/")
async def root():
    """API information."""
    return {
        "name": "Semantic Cache API",
        "version": "1.0.0",
        "endpoints": {
            "query": "POST /api/query",
            "stats": "GET /api/stats",
            "entries": "GET /api/cache/entries",
            "clear": "POST /api/cache/clear",
            "cleanup": "POST /api/cleanup",
            "health": "GET /health",
            "docs": "GET /docs"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
