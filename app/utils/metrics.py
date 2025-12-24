import asyncio
import logging
from app.config import get_settings
from app.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


async def cleanup_task(cache_service):
    """Background task to periodically clean up expired cache entries"""
    settings = get_settings()
    interval = settings.cleanup_interval_seconds

    while True:
        try:
            await asyncio.sleep(interval)

            async with AsyncSessionLocal() as db:
                deleted_count = await cache_service.cleanup_expired_entries(db)

                if deleted_count > 0:
                    logger.info(f"Automatic cleanup: removed {deleted_count} expired entries")

        except Exception as e:
            logger.error(f"Error in cleanup task: {str(e)}")


def start_cleanup_scheduler(cache_service):
    """Start the background cleanup scheduler"""
    try:
        asyncio.create_task(cleanup_task(cache_service))
        logger.info("Cleanup scheduler task created")
    except Exception as e:
        logger.error(f"Error starting cleanup scheduler: {str(e)}")
