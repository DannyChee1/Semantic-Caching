from openai import AsyncOpenAI
from app.config import get_settings
import logging
import time
from typing import List
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Service for generating embeddings using OpenAI"""

    def __init__(self):
        self.settings = get_settings()
        self.client = AsyncOpenAI(api_key=self.settings.openai_api_key)
        self.model = self.settings.embedding_model
        logger.info(f"EmbeddingService initialized with model: {self.model}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def generate_embedding(self, text: str) -> tuple[List[float], float]:
        """
        Generate embedding for given text

        Args:
            text: Input text to embed

        Returns:
            Tuple of (embedding vector, time taken in ms)
        """
        start_time = time.time()

        try:
            response = await self.client.embeddings.create(
                model=self.model,
                input=text,
                encoding_format="float"
            )

            embedding = response.data[0].embedding
            elapsed_ms = (time.time() - start_time) * 1000

            logger.debug(f"Generated embedding in {elapsed_ms:.2f}ms, dimension: {len(embedding)}")
            return embedding, elapsed_ms

        except Exception as e:
            logger.error(f"Error generating embedding: {str(e)}")
            raise

    async def get_embedding_dimension(self) -> int:
        """Get the dimension of embeddings for the current model"""
        # text-embedding-3-small: 1536 dimensions
        # text-embedding-3-large: 3072 dimensions
        # text-embedding-ada-002: 1536 dimensions

        dimension_map = {
            "text-embedding-3-small": 1536,
            "text-embedding-3-large": 3072,
            "text-embedding-ada-002": 1536,
        }

        return dimension_map.get(self.model, 1536)
