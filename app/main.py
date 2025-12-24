from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from contextlib import asynccontextmanager
import logging
from datetime import datetime, timezone

from app.config import get_settings
from app.database import get_db, init_db
from app.schemas import (
    QueryRequest,
    QueryResponse,
    CacheStats,
    HealthResponse
)
from app.services import CacheService
from app.utils.metrics import start_cleanup_scheduler

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()

# Global cache service instance
cache_service = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events"""
    global cache_service

    # Startup
    logger.info("Starting up application...")

    try:
        # Initialize database
        await init_db()
        logger.info("Database initialized")

        # Initialize cache service
        cache_service = CacheService()
        await cache_service.initialize()
        logger.info("Cache service initialized")

        # Start cleanup scheduler
        start_cleanup_scheduler(cache_service)
        logger.info("Cleanup scheduler started")

        logger.info("Application startup complete")

    except Exception as e:
        logger.error(f"Error during startup: {str(e)}")
        raise

    yield

    # Shutdown
    logger.info("Shutting down application...")


# Create FastAPI app
app = FastAPI(
    title=settings.app_name,
    description="AI-powered semantic caching system for optimizing LLM queries",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
async def health_check(db: AsyncSession = Depends(get_db)):
    """Health check endpoint"""
    postgres_connected = False
    qdrant_connected = False

    try:
        await db.execute(text("SELECT 1"))
        await db.commit()
        postgres_connected = True
    except Exception as e:
        logger.error(f"PostgreSQL health check failed: {str(e)}")

    try:
        # Check Qdrant
        if cache_service and cache_service.qdrant_client:
            await cache_service.qdrant_client.get_collections()
            qdrant_connected = True
    except Exception as e:
        logger.error(f"Qdrant health check failed: {str(e)}")

    status = "healthy" if (postgres_connected and qdrant_connected) else "unhealthy"

    return HealthResponse(
        status=status,
        postgres_connected=postgres_connected,
        qdrant_connected=qdrant_connected,
        timestamp=datetime.now(timezone.utc)
    )


@app.post("/api/query", response_model=QueryResponse)
async def process_query(
    request: QueryRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Process a query with semantic caching

    - **query**: The user's query text
    - **force_refresh**: Optional flag to bypass cache and force LLM call
    """
    if not cache_service:
        raise HTTPException(status_code=503, detail="Cache service not initialized")

    try:
        logger.info(f"Processing query: '{request.query[:50]}...' (force_refresh={request.force_refresh})")

        result = await cache_service.process_query(
            query=request.query,
            force_refresh=request.force_refresh,
            db=db
        )

        logger.info(f"Query processed successfully (source={result['metadata']['source']})")

        return QueryResponse(
            response=result["response"],
            metadata=result["metadata"]
        )

    except Exception as e:
        logger.error(f"Error processing query: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error processing query: {str(e)}")


@app.get("/api/stats", response_model=CacheStats)
async def get_statistics(db: AsyncSession = Depends(get_db)):
    """Get cache statistics"""
    if not cache_service:
        raise HTTPException(status_code=503, detail="Cache service not initialized")

    try:
        stats = await cache_service.get_cache_stats(db)
        return CacheStats(**stats)

    except Exception as e:
        logger.error(f"Error getting statistics: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error getting statistics: {str(e)}")


@app.post("/api/cleanup")
async def trigger_cleanup(db: AsyncSession = Depends(get_db)):
    """Manually trigger cache cleanup"""
    if not cache_service:
        raise HTTPException(status_code=503, detail="Cache service not initialized")

    try:
        deleted_count = await cache_service.cleanup_expired_entries(db)
        return {
            "status": "success",
            "deleted_entries": deleted_count,
            "timestamp": datetime.now(timezone.utc)
        }

    except Exception as e:
        logger.error(f"Error during cleanup: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error during cleanup: {str(e)}")


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "query": "/api/query",
            "stats": "/api/stats",
            "health": "/health",
            "cleanup": "/api/cleanup",
            "docs": "/docs"
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
