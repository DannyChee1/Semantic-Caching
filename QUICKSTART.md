# Quick Start Guide

Get the semantic caching system up and running in 5 minutes.

## Prerequisites

- Docker & Docker Compose installed
- OpenAI API key ([Get one here](https://platform.openai.com/api-keys))
- 2GB+ free disk space

## Setup Steps

### 1. Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env with your favorite editor (nano, vim, notepad, etc.)
nano .env
```

**Required changes in `.env`:**
```env
OPENAI_API_KEY=sk-your-actual-openai-key-here
POSTGRES_PASSWORD=choose_a_secure_password
```

### 2. Start the Application

```bash
# Build and start all services
docker-compose up --build

# Or run in background
docker-compose up -d --build
```

**Wait for startup** (~30 seconds). You'll see:
```
semantic-cache-api      | INFO: Application startup complete
semantic-cache-postgres | database system is ready to accept connections
semantic-cache-qdrant   | Qdrant gRPC listening on 6334
```

### 3. Verify It's Working

#### Option A: Using curl (Command Line)

```bash
# Health check
curl http://localhost:3000/health

# Expected response:
# {
#   "status": "healthy",
#   "postgres_connected": true,
#   "qdrant_connected": true,
#   "timestamp": "2024-01-15T10:30:00Z"
# }
```

#### Option B: Using Postman (GUI)

1. **Open Postman** and create a new request
2. **Set method to GET**
3. **Enter URL**: `http://localhost:3000/health`
4. **Click Send**

**Expected response:**
```json
{
  "status": "healthy",
  "postgres_connected": true,
  "qdrant_connected": true,
  "timestamp": "2024-01-15T10:30:00Z"
}
```


### 4. Test Your First Query

#### Option A: Using curl

```bash
# Send a query (FIRST TIME - will call LLM)
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the capital of France?"}'

# Response:
# {
#   "response": "The capital of France is Paris.",
#   "metadata": {
#     "source": "llm",
#     "similarity_score": null,
#     "cache_age_seconds": null,
#     "embedding_time_ms": 45.2,
#     "llm_time_ms": 892.5
#   }
# }
```

```bash
# Send the SAME query again (CACHE HIT!)
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the capital of France?"}'

# Response:
# {
#   "response": "The capital of France is Paris.",
#   "metadata": {
#     "source": "cache",          👈 FROM CACHE!
#     "similarity_score": 1.0,    👈 PERFECT MATCH
#     "cache_age_seconds": 3,
#     "embedding_time_ms": 42.1
#   }
# }
```

#### Option B: Using Postman

1. **Create a new request** in Postman
2. **Set method to POST**
3. **Enter URL**: `http://localhost:3000/api/query`
4. **Go to Headers tab** and add:
   - Key: `Content-Type`
   - Value: `application/json`
5. **Go to Body tab**:
   - Select **raw**
   - Select **JSON** from dropdown
   - Enter this JSON:
   ```json
   {
     "query": "What is the capital of France?"
   }
   ```
6. **Click Send**

**First request response** (from LLM):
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

**Second request response** (from cache):
```json
{
  "response": "The capital of France is Paris.",
  "metadata": {
    "source": "cache",          👈 FROM CACHE!
    "similarity_score": 1.0,    👈 PERFECT MATCH
    "cache_age_seconds": 3,
    "embedding_time_ms": 42.1
  }
}
```

### 5. Test Semantic Similarity

#### Option A: Using curl

```bash
# Try a DIFFERENT wording (should still hit cache!)
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What city is the capital of France?"}'

# Response:
# {
#   "response": "The capital of France is Paris.",
#   "metadata": {
#     "source": "cache",           👈 SEMANTIC MATCH!
#     "similarity_score": 0.94,    👈 HIGH SIMILARITY
#     "cache_age_seconds": 15,
#     "embedding_time_ms": 43.8
#   }
# }
```

#### Option B: Using Postman

1. **Use the same POST request** from step 4
2. **Change the JSON body** to:
   ```json
   {
     "query": "What city is the capital of France?"
   }
   ```
3. **Click Send**

**Expected response:**
```json
{
  "response": "The capital of France is Paris.",
  "metadata": {
    "source": "cache",           👈 SEMANTIC MATCH!
    "similarity_score": 0.94,    👈 HIGH SIMILARITY
    "cache_age_seconds": 15,
    "embedding_time_ms": 43.8
  }
}
```

## Next Steps

### View Statistics

#### Using curl:
```bash
curl http://localhost:3000/api/stats
```

#### Using Postman:
1. Create a new **GET** request
2. URL: `http://localhost:3000/api/stats`
3. Click Send

**Response shows cache performance:**
```json
{
  "total_requests": 3,
  "cache_hits": 2,
  "cache_misses": 1,
  "llm_calls": 1,
  "cache_hit_rate": 66.67,
  "avg_similarity_score": 0.97,
  "total_cache_entries": 1
}
```

### Explore the API

Open in your browser:
- **Interactive Docs**: http://localhost:3000/docs
- **Alternative Docs**: http://localhost:3000/redoc

### Test Different Scenarios

**Time-sensitive query:**

*Using curl:*
```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the weather in New York today?"}'
```

*Using Postman:*
- POST to `http://localhost:3000/api/query`
- Body (JSON): `{"query": "What is the weather in New York today?"}`

**Force refresh (bypass cache):**

*Using curl:*
```bash
curl -X POST http://localhost:3000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the capital of France?", "force_refresh": true}'
```

*Using Postman:*
- POST to `http://localhost:3000/api/query`
- Body (JSON): `{"query": "What is the capital of France?", "force_refresh": true}`

**Trigger manual cleanup:**

*Using curl:*
```bash
curl -X POST http://localhost:3000/api/cleanup
```

*Using Postman:*
- POST to `http://localhost:3000/api/cleanup`
- No body needed

## Common Commands

### View Logs

```bash
# All services
docker-compose logs -f

# Just the API
docker-compose logs -f api

# Just PostgreSQL
docker-compose logs -f postgres

# Just Qdrant
docker-compose logs -f qdrant
```

### Stop Services

```bash
# Stop all services
docker-compose down

# Stop and remove volumes (DELETES ALL DATA!)
docker-compose down -v
```

### Restart Services

```bash
# Restart everything
docker-compose restart

# Restart just the API
docker-compose restart api
```

### Access Databases Directly

```bash
# PostgreSQL
docker exec -it semantic-cache-postgres psql -U cacheuser -d semantic_cache

# Qdrant Web UI
# Open http://localhost:6333/dashboard in your browser
```

## Troubleshooting

### Service Won't Start

```bash
# Check if ports are already in use
lsof -i :3000  # FastAPI
lsof -i :5432  # PostgreSQL
lsof -i :6333  # Qdrant

# Change ports in docker-compose.yml if needed
```

### "Cache service not initialized"

Wait 10-15 seconds after `docker-compose up`. Services need time to start.

```bash
# Watch logs until you see "Application startup complete"
docker-compose logs -f api
```

### Reset Everything

```bash
# Nuclear option - delete everything and start fresh
docker-compose down -v
docker-compose up --build
```

## Testing at Scale

### Simple Load Test

```bash
# Install Apache Bench
sudo apt-get install apache2-utils  # Linux
brew install httpd  # macOS

# Create test payload
echo '{"query": "What is Python?"}' > query.json

# Run 100 requests with 10 concurrent connections
ab -n 100 -c 10 -p query.json -T application/json \
  http://localhost:3000/api/query

# You should see cache hit rate increase!
```

### Python Load Test

```python
import asyncio
import aiohttp

async def test_query(session, query):
    async with session.post(
        "http://localhost:3000/api/query",
        json={"query": query}
    ) as resp:
        return await resp.json()

async def main():
    async with aiohttp.ClientSession() as session:
        # Test same query 100 times
        tasks = [test_query(session, "What is Python?") for _ in range(100)]
        results = await asyncio.gather(*tasks)

        cache_hits = sum(1 for r in results if r["metadata"]["source"] == "cache")
        print(f"Cache hit rate: {cache_hits / len(results) * 100:.2f}%")

asyncio.run(main())
```

## Configuration Tips

### Optimize for Cost

```env
# .env
SIMILARITY_THRESHOLD=0.80        # More aggressive caching
CACHE_TTL_SECONDS=7200          # Cache longer (2 hours)
LLM_MODEL=gpt-4o-mini           # Cheapest model
```

### Optimize for Accuracy

```env
# .env
SIMILARITY_THRESHOLD=0.92        # Stricter matching
EMBEDDING_MODEL=text-embedding-3-large  # Better embeddings
LLM_MODEL=gpt-4o                # Better responses
```

### Optimize for Real-Time Data

```env
# .env
TIME_SENSITIVE_TTL_SECONDS=60   # Very short TTL for time-sensitive
CACHE_TTL_SECONDS=1800          # 30 min for general queries
```

## Project Structure Reference

```
AI-Semantic-Caching/
├── app/
│   ├── main.py              # 👈 Start here
│   ├── config.py            # Environment variables
│   ├── services/
│   │   ├── cache_service.py  # Main caching logic
│   │   ├── embedding_service.py
│   │   └── llm_service.py
│   └── models.py            # Database models
├── docker-compose.yml       # 👈 Service orchestration
├── .env                     # 👈 Your configuration
└── README.md               # Full documentation
```

## What to Do Next

1. ✅ **Read README.md** - Comprehensive architecture & design decisions
2. ✅ **Read SUGGESTIONS.md** - Advanced features to implement
3. ✅ **Explore the API** - Try different queries at http://localhost:3000/docs
4. ✅ **Monitor Performance** - Watch `/api/stats` endpoint
5. ✅ **Test Edge Cases** - Time-sensitive queries, similar questions, etc.

## Getting Help

**View logs for errors:**
```bash
docker-compose logs -f
```

**Check health status:**
```bash
# Using curl
curl http://localhost:3000/health

# Or using Postman: GET http://localhost:3000/health
```

**Verify each service:**
```bash
docker ps  # All containers should be "Up"
curl http://localhost:6333/healthz  # Qdrant
docker exec semantic-cache-postgres pg_isready  # PostgreSQL
```

## Demo Script

For your demo video, here's a recommended flow:

1. **Start services** - Show `docker-compose up`
2. **Explain architecture** - Quick diagram walkthrough
3. **Test exact match** - Same query twice, show cache hit
4. **Test semantic match** - Different wording, show similarity score
5. **Show statistics** - Demonstrate cache performance
6. **Discuss scaling** - Explain how it handles load
7. **Show cost savings** - Calculate LLM calls avoided

Good luck with your implementation! 🚀
