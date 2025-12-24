-- Create the cache_entries table
CREATE TABLE IF NOT EXISTS cache_entries (
    id SERIAL PRIMARY KEY,
    query_text TEXT NOT NULL,
    response_text TEXT NOT NULL,
    vector_id VARCHAR(255) UNIQUE NOT NULL,
    is_time_sensitive BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE,
    access_count INTEGER DEFAULT 0,
    last_accessed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for better performance
CREATE INDEX IF NOT EXISTS idx_cache_entries_vector_id ON cache_entries(vector_id);
CREATE INDEX IF NOT EXISTS idx_cache_entries_expires_at ON cache_entries(expires_at);
CREATE INDEX IF NOT EXISTS idx_cache_entries_created_at ON cache_entries(created_at);

-- Create cache_statistics table for metrics
CREATE TABLE IF NOT EXISTS cache_statistics (
    id SERIAL PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    total_requests INTEGER DEFAULT 0,
    cache_hits INTEGER DEFAULT 0,
    cache_misses INTEGER DEFAULT 0,
    llm_calls INTEGER DEFAULT 0,
    avg_similarity_score FLOAT DEFAULT 0.0,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Function to automatically delete expired entries
CREATE OR REPLACE FUNCTION delete_expired_cache_entries()
RETURNS void AS $$
BEGIN
    DELETE FROM cache_entries
    WHERE expires_at IS NOT NULL AND expires_at < CURRENT_TIMESTAMP;
END;
$$ LANGUAGE plpgsql;

-- Create a function to update statistics
CREATE OR REPLACE FUNCTION update_cache_statistics(
    p_is_cache_hit BOOLEAN,
    p_similarity_score FLOAT DEFAULT NULL
)
RETURNS void AS $$
DECLARE
    v_today DATE := CURRENT_DATE;
BEGIN
    INSERT INTO cache_statistics (date, total_requests, cache_hits, cache_misses, llm_calls, avg_similarity_score)
    VALUES (
        v_today,
        1,
        CASE WHEN p_is_cache_hit THEN 1 ELSE 0 END,
        CASE WHEN p_is_cache_hit THEN 0 ELSE 1 END,
        CASE WHEN p_is_cache_hit THEN 0 ELSE 1 END,
        COALESCE(p_similarity_score, 0.0)
    )
    ON CONFLICT (date) DO UPDATE SET
        total_requests = cache_statistics.total_requests + 1,
        cache_hits = cache_statistics.cache_hits + CASE WHEN p_is_cache_hit THEN 1 ELSE 0 END,
        cache_misses = cache_statistics.cache_misses + CASE WHEN p_is_cache_hit THEN 0 ELSE 1 END,
        llm_calls = cache_statistics.llm_calls + CASE WHEN p_is_cache_hit THEN 0 ELSE 1 END,
        avg_similarity_score = (
            (cache_statistics.avg_similarity_score * cache_statistics.total_requests + COALESCE(p_similarity_score, 0.0)) /
            (cache_statistics.total_requests + 1)
        ),
        updated_at = CURRENT_TIMESTAMP;
END;
$$ LANGUAGE plpgsql;
