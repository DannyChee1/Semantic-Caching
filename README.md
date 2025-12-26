# AI Semantic Caching System

A high-performance semantic caching system built with FastAPI, Qdrant, and PostgreSQL that reduces LLM API costs by caching and retrieving semantically similar queries.

## Architecture Overview

![Architecture Diagram](images/architecture.png)

### Component Responsibilities

1. **FastAPI**: REST API server handling HTTP requests
2. **Qdrant**: Vector database for ANN/KNN similarity search
3. **PostgreSQL**: Relational database for query-response pairs and metadata
4. **OpenAI Embeddings**: Converts queries to vector embeddings
5. **OpenAI LLM**: Generates responses for cache misses

## Quick Start

### Prerequisites

- Docker and Docker Compose
- OpenAI API key

### Setup Instructions

1. **Clone the repository** (or navigate to the project directory)

2. **Create environment file**
   ```bash
   cp .env.example .env
   ```

3. **Edit `.env` file with your credentials**
   ```env
   OPENAI_API_KEY=your_actual_openai_api_key
   POSTGRES_PASSWORD=your_secure_password
   ```

4. **Start the application**
   ```bash
   docker-compose up --build
   ```

5. **Access the API documentation (Optional)**
   - Swagger: http://localhost:3000/docs

### Example Usage

#### Submit a query (first time - cache miss)

```bash
curl -X POST "http://localhost:3000/api/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is the capital of France?",
    "force_refresh": false
  }'
```

**Response:**
```json
{
  "response": "The capital of France is Paris.",
  "metadata": {
    "source": "llm",
    "similarity_score": null,
    "cache_age_seconds": null,
    "embedding_time_ms": 45.2,
    "llm_time_ms": 892.5
  }
}
```

#### Same query again (cache hit)

```bash
curl -X POST "http://localhost:3000/api/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is the capital of France?",
    "force_refresh": false
  }'
```

**Response:**
```json
{
  "response": "The capital of France is Paris.",
  "metadata": {
    "source": "cache",
    "similarity_score": 1.0,
    "cache_age_seconds": 5,
    "embedding_time_ms": 42.1
  }
}
```

#### Similar query (semantic cache hit)

```bash
curl -X POST "http://localhost:3000/api/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What city is the capital of France?"
  }'
```

**Response:**
```json
{
  "response": "The capital of France is Paris.",
  "metadata": {
    "source": "cache",
    "similarity_score": 0.94,
    "cache_age_seconds": 15,
    "embedding_time_ms": 43.8
  }
}
```

#### Get cache statistics

```bash
curl http://localhost:3000/api/stats
```

**Response:**
```json
{
  "total_requests": 150,
  "cache_hits": 98,
  "cache_misses": 52,
  "llm_calls": 52,
  "cache_hit_rate": 65.33,
  "avg_similarity_score": 0.8923,
  "total_cache_entries": 52
}
```

## Design Decisions

### 1. Embedding Model Selection

**Choice: OpenAI `text-embedding-3-small`**
- **Cost-effective**: 5x cheaper than `text-embedding-3-large`
- **Fast**: Lower dimensional space (1536 vs 3072) means faster similarity searches
- **Sufficient accuracy**: 0.85+ similarity threshold works well for semantic matching
- **Good balance**: Excellent trade-off between cost, speed, and accuracy

**Alternatives:**
- `text-embedding-3-large`: Better accuracy but 5x more expensive and slower
- SBERT/BAAI/Qwen-8B: Self-hosted/Managed APIs, more complex

### 2. Vector Database: Qdrant
- **Purpose-built for vectors**: Optimized for ANN (Approximate Nearest Neighbor) search
- **HNSW algorithm**: Fast approximate nearest neighbor search (O(log n))
- **Filtering capabilities**: Can filter by metadata while searching
- **Easy scaling**: Supports sharding and replication
- **Docker-friendly**: Simple deployment and management

**Alternatives:**
- Pinecone: Great but proprietary and expensive at scale
- Weaviate: More complex setup
- pgvector: Good but slower for large datasets

### 3. Dual Storage Strategy

**PostgreSQL for metadata + Qdrant for vectors**

**Rationale:**
- **Separation of concerns**: Each database does what it's best at
- **PostgreSQL strengths**:
  - Complex queries and analytics
  - ACID transactions
  - Automated cleanup with SQL functions
  - Time-based features (TTL, expiration)

- **Qdrant strengths**:
  - Ultra-fast vector similarity search
  - Efficient storage of high-dimensional data
  - Scalable vector operations

### 4. Hybrid Similarity Matching

**Multi-signal approach combining vector similarity with lexical features:**

1. **Vector Similarity (Primary)**: Cosine similarity between query embeddings
2. **Lexical Matching (Boost)**: Jaccard similarity of keyword overlap
3. **Abbreviation Detection**: Recognizes AI↔artificial intelligence, ML↔machine learning, etc.

**Hybrid Score Formula:**
```
final_score = vector_score + (0.15 * lexical_score) + abbreviation_bonus
```

**Two-Stage Retrieval:**
1. **Stage 1**: Broad vector search with lower threshold (0.70) to get candidates
2. **Stage 2**: Rerank with lexical boost to find best match above 0.85

**Default Threshold: 0.85 (configurable)**

✅ **Cache Hits:**
- "What is the capital of France?" vs "Tell me the capital of France" → 0.99+
- "What is AI?" vs "What is artificial intelligence?" → 0.95+ (with abbreviation bonus)
- "Who invented the telephone?" vs "Who created the telephone?" → 0.90+

❌ **Cache Misses (Related but Different):**
- "What is Python?" vs "What is JavaScript?" → Different topics
- "What is machine learning?" vs "What are the types of machine learning?" → Different questions

**Note:** The hybrid approach catches more paraphrases and abbreviations than pure vector matching.

### 5. Time-Sensitive Query Detection

**Automatic detection with keyword matching**

**Time-sensitive queries** (TTL = 300s):
- Weather, news, stock prices, sports scores
- Keywords: "today", "now", "current", "latest", "live"

**Evergreen queries** (TTL = 3600s):
- Historical facts, definitions, general knowledge
- No time-sensitive keywords

**Why this matters:**
- Prevents stale data: "What's the weather today?" shouldn't return yesterday's cache
- Optimizes cache usage: Facts like "Who was the first president?" can be cached longer

### 6. Asynchronous Architecture

**Fully async with `asyncio` and `AsyncOpenAI`**

**Benefits:**
- **Non-blocking I/O**: Handle multiple requests concurrently
- **Better throughput**: Single server can handle 100+ concurrent requests
- **Resource efficiency**: Less memory overhead than threading
- **Fast API calls**: OpenAI SDK calls don't block other requests

### 7. Automatic Cache Cleanup

**PostgreSQL-based cleanup with background scheduler**

**Implementation:**
- Background task runs every hour (configurable)
- Deletes expired entries from both PostgreSQL and Qdrant
- Maintains cache efficiency and prevents bloat
- PostgreSQL function ensures consistency

## API Documentation

### Endpoints

#### POST `/api/query`

Process a query with semantic caching.

**Request:**
```json
{
  "query": "string",
  "force_refresh": false  // optional
}
```

**Response:**
```json
{
  "response": "string",
  "metadata": {
    "source": "cache" | "llm",
    "similarity_score": 0.92,  // null if from LLM
    "cache_age_seconds": 120,  // null if from LLM
    "embedding_time_ms": 45.2,
    "llm_time_ms": 892.5  // null if from cache
  }
}
```

#### GET `/api/stats`

Get cache performance statistics.

**Response:**
```json
{
  "total_requests": 150,
  "cache_hits": 98,
  "cache_misses": 52,
  "llm_calls": 52,
  "cache_hit_rate": 65.33,
  "avg_similarity_score": 0.8923,
  "total_cache_entries": 52
}
```

#### GET `/health`

Health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "postgres_connected": true,
  "qdrant_connected": true,
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### GET `/api/cache/entries`

List cached entries with pagination.

**Query Parameters:**
- `page` (int, default: 1): Page number
- `page_size` (int, default: 20, max: 100): Entries per page

**Response:**
```json
{
  "entries": [
    {
      "id": 1,
      "query_text": "What is the capital of France?",
      "is_time_sensitive": false,
      "created_at": "2024-01-15T10:00:00Z",
      "expires_at": "2024-01-15T11:00:00Z",
      "access_count": 5
    }
  ],
  "total": 52,
  "page": 1,
  "page_size": 20
}
```

#### POST `/api/cache/clear`

Clear all cache entries.

**Response:**
```json
{
  "status": "success",
  "deleted_entries": 52,
  "timestamp": "2024-01-15T10:30:00Z"
}
```

#### POST `/api/cleanup`

Manually trigger cleanup of expired entries.

**Response:**
```json
{
  "status": "success",
  "deleted_entries": 15,
  "timestamp": "2024-01-15T10:30:00Z"
}
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | - | OpenAI API key (required) |
| `LLM_MODEL` | `gpt-4o-mini` | OpenAI model for completions |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | OpenAI embedding model |
| `SIMILARITY_THRESHOLD` | `0.85` | Minimum similarity for cache hits |
| `CACHE_TTL_SECONDS` | `3600` | Default cache TTL (1 hour) |
| `TIME_SENSITIVE_TTL_SECONDS` | `300` | TTL for time-sensitive queries (5 min) |
| `MAX_CACHE_SIZE` | `10000` | Maximum cache entries |
| `CLEANUP_INTERVAL_SECONDS` | `3600` | Cleanup frequency (1 hour) |
| `ENABLE_RERANKING` | `true` | Enable two-stage retrieval with reranking |
| `RERANK_TOP_K` | `5` | Number of candidates to rerank |
| `ENABLE_LEXICAL_MATCHING` | `true` | Enable lexical similarity boost |
| `ENABLE_ABBREVIATION_MATCHING` | `true` | Enable abbreviation detection |
| `ENABLE_QUANTIZATION` | `true` | Enable INT8 quantization for memory efficiency |
| `POSTGRES_DB` | `semantic_cache` | PostgreSQL database name |
| `POSTGRES_USER` | `cacheuser` | PostgreSQL username |
| `POSTGRES_PASSWORD` | - | PostgreSQL password (required) |

### Tuning for Your Use Case

**High-accuracy requirements:**
```env
SIMILARITY_THRESHOLD=0.92
EMBEDDING_MODEL=text-embedding-3-large
```

**Cost optimization:**
```env
SIMILARITY_THRESHOLD=0.82
CACHE_TTL_SECONDS=7200
LLM_MODEL=gpt-4o-mini
```

**Real-time data:**
```env
TIME_SENSITIVE_TTL_SECONDS=60
CACHE_TTL_SECONDS=1800
```

## Performance & Optimization

### Current Performance Characteristics

**Embedding Generation:**
- Average: 40-60ms
- OpenAI API latency dominates

**Vector Search (Qdrant):**
- Average: 5-15ms for 10k vectors
- Scales to O(log n) with HNSW

**PostgreSQL Lookup:**
- Average: 2-5ms
- Indexed on `vector_id`

**LLM Call (gpt-4o-mini):**
- Average: 800-1500ms
- Varies by query complexity

**Total Response Time:**
- Cache hit: 50-80ms (94% faster)
- Cache miss: 850-1600ms

### Optimization Opportunities

1. **Redis Layer** for hot cache
   - Add Redis for frequently accessed queries
   - Check Redis → Qdrant → LLM
   - Could reduce cache hits to <10ms

2. **Batch Processing**
   - Process multiple queries in parallel
   - Batch embed multiple queries at once
   - 30-40% improvement for bulk requests

3. **Embedding Cache**
   - Cache embeddings separately for common prefixes
   - Useful for variations: "What is...", "How do..."

4. **Qdrant Quantization** (Implemented)
   - INT8 scalar quantization enabled by default
   - Reduces memory usage with minimal accuracy loss

5. **Pre-warming**
   - Pre-populate cache with common queries
   - Analyze query patterns and pre-compute embeddings

## Scaling Considerations

### Vertical Scaling (Single Instance)

**Current capacity:**
- 100-200 concurrent requests
- 10,000 cache entries
- ~2GB RAM usage

**Scale to:**
- 500+ concurrent requests with more CPU cores
- 100,000+ entries with 8GB RAM
- Add read replicas for PostgreSQL

### Horizontal Scaling

**Load Balancing:**
```
┌─────────┐
│  Nginx  │
└────┬────┘
     │
     ├─► FastAPI Instance 1
     ├─► FastAPI Instance 2
     └─► FastAPI Instance 3
          │
          ▼
    ┌──────────────┐
    │ Shared Qdrant│
    │ & PostgreSQL │
    └──────────────┘
```

**Database Scaling:**
1. **PostgreSQL**:
   - Read replicas for statistics
   - Partitioning by date
   - Connection pooling (pgBouncer)

2. **Qdrant**:
   - Sharding by collection
   - Replication for HA
   - Distributed deployment

### Cost Analysis

**Without Caching:**
- 10,000 requests/day
- $0.05 per LLM call
- **Cost: $500/day**

**With 70% Cache Hit Rate:**
- 7,000 cache hits (free)
- 3,000 LLM calls
- **Cost: $150/day**
- **Savings: $350/day (70%)**

**Infrastructure costs:**
- Docker containers: ~$50/month
- Well worth it at any scale >1000 requests/day

## Testing

### Benchmark Suite

Run the comprehensive benchmark test to evaluate cache performance:

```bash
# Install test dependencies
pip install aiohttp

# Run benchmark (clear cache first)
python tests/benchmark.py --clear-cache

# Run with load test
python tests/benchmark.py --clear-cache --load-test

# Custom API URL
python tests/benchmark.py --api-url http://localhost:3000
```

**Benchmark Categories:**
- Exact Duplicates (should always hit)
- Semantic Paraphrases (should hit with high similarity)
- Abbreviation Matching (AI↔artificial intelligence)
- Related but Different (should NOT hit)
- Unrelated Queries (should NOT hit)
- Time-Sensitive Queries
- Edge Cases (special characters, long/short queries)

**Sample Output:**
```
BENCHMARK RESULTS
======================================================================

OVERALL RESULTS:
  Total tests:  30
  Passed:       28
  Failed:       2
  Pass rate:    93.3%

RESULTS BY CATEGORY:
----------------------------------------------------------------------
Category                       Pass/Total   Rate       Avg Sim    Avg Time
----------------------------------------------------------------------
Exact Duplicates               2/2          100.0%     1.0000     45.2ms
Semantic Paraphrases           8/9           88.9%     0.9234     52.1ms
Abbreviation Matching          2/2          100.0%     0.9512     48.7ms
Related but Different          5/5          100.0%     0.7823     51.3ms
----------------------------------------------------------------------
```

### Manual Testing

#### Test basic query

```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is Python?"}'
```

#### Test cache hit (repeat same query)

```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is Python?"}'
```

#### Test semantic similarity

```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Can you explain what Python is?"}'
```

#### Test time-sensitive query

```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the weather today in San Francisco?"}'
```

#### Force refresh (bypass cache)

```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is Python?", "force_refresh": true}'
```

#### Check statistics

```bash
curl http://localhost:3000/api/stats
```

### Load Testing (Basic)

#### Create test payload file

```bash
echo '{"query": "Test query"}' > query.json
```

#### Run load test with Apache Bench

```bash
ab -n 100 -c 10 -p query.json -T application/json \
  http://localhost:3000/api/query
```

### Monitoring

**Key Metrics to Track:**
- Cache hit rate (target: >60%)
- Average similarity score (should be >0.85 for hits)
- Response times (cache: <100ms, LLM: <2s)
- LLM API costs
- Database connection pool usage

## Project Structure

```
AI-Semantic-Caching/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI application
│   ├── config.py                  # Configuration management
│   ├── models.py                  # SQLAlchemy models
│   ├── schemas.py                 # Pydantic schemas
│   ├── database.py                # Database setup
│   ├── services/
│   │   ├── __init__.py
│   │   ├── embedding_service.py   # OpenAI embeddings
│   │   ├── llm_service.py         # OpenAI completions
│   │   ├── cache_service.py       # Main caching logic
│   │   ├── reranker_service.py    # Two-stage reranking
│   │   └── lexical_matcher.py     # Lexical similarity
│   ├── data/
│   │   └── abbreviations.py       # Abbreviation mappings
│   └── utils/
│       ├── __init__.py
│       └── metrics.py             # Background tasks
├── tests/
│   ├── __init__.py
│   ├── test_cases.py              # Benchmark test cases
│   └── benchmark.py               # Benchmark runner
├── docker-compose.yml             # Docker orchestration
├── Dockerfile                     # FastAPI container
├── requirements.txt               # Python dependencies
├── init.sql                       # PostgreSQL initialization
├── .env.example                   # Environment template
├── .gitignore
├── .dockerignore
└── README.md
```

## Troubleshooting

### Common Issues

**"Cache service not initialized"**
- Wait 10-15 seconds after `docker-compose up` for services to start
- Check `docker-compose logs api` for errors

**"Error connecting to Qdrant"**
- Verify Qdrant container is running: `docker ps | grep qdrant`
- Check health: `curl http://localhost:6333/healthz`

**"PostgreSQL connection failed"**
- Verify credentials in `.env` match `docker-compose.yml`
- Check logs: `docker-compose logs postgres`

**Low cache hit rate (<40%)**
- Lower `SIMILARITY_THRESHOLD` (try 0.80)
- Check if queries are too diverse
- Verify embedding model is appropriate

## Future Enhancements

1. **Multi-language Support**: Detect and handle queries in different languages
2. **Query Normalization**: Preprocess queries to improve matching (lowercasing, stemming)
3. **Hierarchical Caching**: Different thresholds for different confidence levels
4. **Active Learning**: Identify and pre-cache trending queries
5. **Cost Analytics**: Detailed breakdown of savings per query type
6. **A/B Testing**: Compare different embedding models and thresholds
7. **Grafana Dashboard**: Real-time monitoring and visualization

## License

This project is part of the Boardy AI technical assessment.

## Support

For issues or questions, please refer to the Docker logs:

```bash
docker-compose logs -f
```
