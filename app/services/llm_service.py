from openai import AsyncOpenAI
from app.config import get_settings
import logging
import time
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class LLMService:
    """Service for making LLM calls to OpenAI"""

    def __init__(self):
        self.settings = get_settings()
        self.client = AsyncOpenAI(api_key=self.settings.openai_api_key)
        self.model = self.settings.llm_model
        logger.info(f"LLMService initialized with model: {self.model}")

    def _is_time_sensitive_query(self, query: str) -> bool:
        """
        Determine if a query is time-sensitive

        Time-sensitive queries should have shorter TTL
        """
        time_sensitive_keywords = [
            "today", "now", "current", "latest", "recent",
            "weather", "news", "stock", "price", "score",
            "live", "ongoing", "happening", "this week",
            "this month", "yesterday", "tomorrow"
        ]

        query_lower = query.lower()
        return any(keyword in query_lower for keyword in time_sensitive_keywords)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def get_completion(self, query: str) -> tuple[str, float, bool]:
        """
        Get completion from LLM

        Args:
            query: User query

        Returns:
            Tuple of (response text, time taken in ms, is_time_sensitive)
        """
        start_time = time.time()

        try:
            is_time_sensitive = self._is_time_sensitive_query(query)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a helpful assistant. Provide accurate, concise, and informative responses."
                    },
                    {
                        "role": "user",
                        "content": query
                    }
                ],
                temperature=0.7,
                max_tokens=500
            )

            response_text = response.choices[0].message.content
            elapsed_ms = (time.time() - start_time) * 1000

            logger.info(f"LLM response generated in {elapsed_ms:.2f}ms (time_sensitive={is_time_sensitive})")
            return response_text, elapsed_ms, is_time_sensitive

        except Exception as e:
            logger.error(f"Error getting LLM completion: {str(e)}")
            raise
