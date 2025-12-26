#!/usr/bin/env python3
"""
Semantic Cache Benchmark Runner

Runs all test cases against the API and reports performance statistics.

Usage:
    python tests/benchmark.py [--api-url http://localhost:3000] [--clear-cache]
"""

import asyncio
import aiohttp
import argparse
import time
from collections import defaultdict
from typing import Dict, List, Tuple, Any
from dataclasses import dataclass, field

from test_cases import TEST_CASES, LOAD_TEST_QUERIES, CATEGORIES


@dataclass
class TestResult:
    """Result of a single test case."""
    original_query: str
    variant_query: str
    expected_hit: bool
    actual_hit: bool
    similarity_score: float
    response_time_ms: float
    category: str
    passed: bool


@dataclass
class CategoryStats:
    """Statistics for a category."""
    total: int = 0
    passed: int = 0
    failed: int = 0
    avg_similarity: float = 0.0
    avg_response_time_ms: float = 0.0
    similarities: List[float] = field(default_factory=list)
    response_times: List[float] = field(default_factory=list)


class BenchmarkRunner:
    """Runs benchmark tests against the semantic cache API."""

    def __init__(self, api_url: str = "http://localhost:3000"):
        self.api_url = api_url.rstrip("/")
        self.results: List[TestResult] = []
        self.category_stats: Dict[str, CategoryStats] = defaultdict(CategoryStats)

    async def check_health(self, session: aiohttp.ClientSession) -> bool:
        """Check if API is healthy."""
        try:
            async with session.get(f"{self.api_url}/health") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("status") == "healthy"
        except Exception as e:
            print(f"Health check failed: {e}")
        return False

    async def clear_cache(self, session: aiohttp.ClientSession) -> bool:
        """Clear all cache entries."""
        try:
            async with session.post(f"{self.api_url}/api/cache/clear") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"Cache cleared: {data.get('deleted_entries', 0)} entries deleted")
                    return True
        except Exception as e:
            print(f"Clear cache failed: {e}")
        return False

    async def query(
        self,
        session: aiohttp.ClientSession,
        query: str,
        force_refresh: bool = False
    ) -> Tuple[Dict[str, Any], float]:
        """Send a query to the API and return response with timing."""
        start = time.perf_counter()
        try:
            async with session.post(
                f"{self.api_url}/api/query",
                json={"query": query, "forceRefresh": force_refresh}
            ) as resp:
                elapsed_ms = (time.perf_counter() - start) * 1000
                if resp.status == 200:
                    data = await resp.json()
                    return data, elapsed_ms
                else:
                    text = await resp.text()
                    return {"error": text, "status": resp.status}, elapsed_ms
        except Exception as e:
            elapsed_ms = (time.perf_counter() - start) * 1000
            return {"error": str(e)}, elapsed_ms

    async def run_test_case(
        self,
        session: aiohttp.ClientSession,
        original_query: str,
        variant_query: str,
        expected_hit: bool,
        category: str
    ) -> TestResult:
        """Run a single test case."""
        # Step 1: Cache the original query
        await self.query(session, original_query, force_refresh=True)

        # Small delay to ensure caching is complete
        await asyncio.sleep(0.1)

        # Step 2: Query with the variant
        response, response_time = await self.query(session, variant_query)

        # Parse result
        metadata = response.get("metadata", {})
        source = metadata.get("source", "unknown")
        similarity = metadata.get("similarity_score", 0.0) or 0.0
        actual_hit = source == "cache"

        # Determine if test passed
        if expected_hit is None:
            passed = True  # Uncertain cases always pass
        else:
            passed = actual_hit == expected_hit

        return TestResult(
            original_query=original_query,
            variant_query=variant_query,
            expected_hit=expected_hit,
            actual_hit=actual_hit,
            similarity_score=similarity,
            response_time_ms=response_time,
            category=category,
            passed=passed
        )

    async def run_all_tests(self, session: aiohttp.ClientSession) -> None:
        """Run all test cases."""
        print("\n" + "=" * 70)
        print("RUNNING SEMANTIC CACHE BENCHMARK")
        print("=" * 70 + "\n")

        total = len(TEST_CASES)
        for i, (original, variant, expected, category) in enumerate(TEST_CASES, 1):
            print(f"[{i}/{total}] Testing: {category}", end=" ... ")

            result = await self.run_test_case(
                session, original, variant, expected, category
            )
            self.results.append(result)

            # Update category stats
            stats = self.category_stats[category]
            stats.total += 1
            stats.similarities.append(result.similarity_score)
            stats.response_times.append(result.response_time_ms)

            if result.passed:
                stats.passed += 1
                print(f"PASS (sim: {result.similarity_score:.4f})")
            else:
                stats.failed += 1
                expected_str = "HIT" if expected else "MISS"
                actual_str = "HIT" if result.actual_hit else "MISS"
                print(f"FAIL (expected {expected_str}, got {actual_str}, sim: {result.similarity_score:.4f})")

    async def run_load_test(
        self,
        session: aiohttp.ClientSession,
        iterations: int = 3
    ) -> Dict[str, float]:
        """Run load test with repeated queries."""
        print("\n" + "=" * 70)
        print("RUNNING LOAD TEST")
        print("=" * 70 + "\n")

        # First, cache all queries
        print("Caching initial queries...")
        for query in LOAD_TEST_QUERIES:
            await self.query(session, query, force_refresh=True)

        await asyncio.sleep(0.5)

        # Run repeated queries
        cache_times = []
        print(f"Running {iterations} iterations of {len(LOAD_TEST_QUERIES)} queries...")

        for i in range(iterations):
            for query in LOAD_TEST_QUERIES:
                _, elapsed = await self.query(session, query)
                cache_times.append(elapsed)

        avg_cache_time = sum(cache_times) / len(cache_times) if cache_times else 0
        min_cache_time = min(cache_times) if cache_times else 0
        max_cache_time = max(cache_times) if cache_times else 0

        print(f"\nLoad Test Results:")
        print(f"  Total queries: {len(cache_times)}")
        print(f"  Avg response time: {avg_cache_time:.2f}ms")
        print(f"  Min response time: {min_cache_time:.2f}ms")
        print(f"  Max response time: {max_cache_time:.2f}ms")

        return {
            "total_queries": len(cache_times),
            "avg_time_ms": avg_cache_time,
            "min_time_ms": min_cache_time,
            "max_time_ms": max_cache_time
        }

    def calculate_stats(self) -> None:
        """Calculate final statistics for each category."""
        for category, stats in self.category_stats.items():
            if stats.similarities:
                stats.avg_similarity = sum(stats.similarities) / len(stats.similarities)
            if stats.response_times:
                stats.avg_response_time_ms = sum(stats.response_times) / len(stats.response_times)

    def print_report(self) -> None:
        """Print the final benchmark report."""
        self.calculate_stats()

        print("\n" + "=" * 70)
        print("BENCHMARK RESULTS")
        print("=" * 70)

        # Overall stats
        total_tests = len(self.results)
        passed_tests = sum(1 for r in self.results if r.passed)
        failed_tests = total_tests - passed_tests
        pass_rate = (passed_tests / total_tests * 100) if total_tests > 0 else 0

        print(f"\nOVERALL RESULTS:")
        print(f"  Total tests:  {total_tests}")
        print(f"  Passed:       {passed_tests}")
        print(f"  Failed:       {failed_tests}")
        print(f"  Pass rate:    {pass_rate:.1f}%")

        # Category breakdown
        print(f"\nRESULTS BY CATEGORY:")
        print("-" * 70)
        print(f"{'Category':<30} {'Pass/Total':<12} {'Rate':<10} {'Avg Sim':<10} {'Avg Time'}")
        print("-" * 70)

        for category, display_name in CATEGORIES.items():
            stats = self.category_stats.get(category)
            if stats and stats.total > 0:
                rate = (stats.passed / stats.total * 100)
                print(f"{display_name:<30} {stats.passed}/{stats.total:<10} {rate:>5.1f}%    {stats.avg_similarity:>7.4f}   {stats.avg_response_time_ms:>6.1f}ms")

        print("-" * 70)

        # Failed tests detail
        failed_results = [r for r in self.results if not r.passed]
        if failed_results:
            print(f"\nFAILED TESTS DETAIL:")
            print("-" * 70)
            for r in failed_results:
                expected = "HIT" if r.expected_hit else "MISS"
                actual = "HIT" if r.actual_hit else "MISS"
                print(f"\n  Category: {CATEGORIES.get(r.category, r.category)}")
                print(f"  Original: {r.original_query[:60]}...")
                print(f"  Variant:  {r.variant_query[:60]}...")
                print(f"  Expected: {expected}, Got: {actual}, Similarity: {r.similarity_score:.4f}")

        # Cache performance summary
        cache_hits = sum(1 for r in self.results if r.actual_hit)
        cache_misses = total_tests - cache_hits
        hit_rate = (cache_hits / total_tests * 100) if total_tests > 0 else 0

        print(f"\nCACHE PERFORMANCE:")
        print(f"  Cache hits:   {cache_hits}")
        print(f"  Cache misses: {cache_misses}")
        print(f"  Hit rate:     {hit_rate:.1f}%")

        # Similarity distribution
        all_sims = [r.similarity_score for r in self.results if r.similarity_score > 0]
        if all_sims:
            print(f"\nSIMILARITY DISTRIBUTION:")
            print(f"  Average:  {sum(all_sims)/len(all_sims):.4f}")
            print(f"  Min:      {min(all_sims):.4f}")
            print(f"  Max:      {max(all_sims):.4f}")

        print("\n" + "=" * 70)


async def main():
    parser = argparse.ArgumentParser(description="Semantic Cache Benchmark Runner")
    parser.add_argument(
        "--api-url",
        default="http://localhost:3000",
        help="API base URL (default: http://localhost:3000)"
    )
    parser.add_argument(
        "--clear-cache",
        action="store_true",
        help="Clear cache before running tests"
    )
    parser.add_argument(
        "--load-test",
        action="store_true",
        help="Run load test after benchmark"
    )
    parser.add_argument(
        "--load-iterations",
        type=int,
        default=3,
        help="Number of load test iterations (default: 3)"
    )

    args = parser.parse_args()

    runner = BenchmarkRunner(api_url=args.api_url)

    async with aiohttp.ClientSession() as session:
        # Health check
        print(f"Connecting to API at {args.api_url}...")
        if not await runner.check_health(session):
            print("ERROR: API is not healthy. Make sure the service is running.")
            print("Start with: docker-compose up")
            return
        print("API is healthy!\n")

        # Clear cache if requested
        if args.clear_cache:
            print("Clearing cache...")
            await runner.clear_cache(session)
            await asyncio.sleep(0.5)

        # Run benchmark
        await runner.run_all_tests(session)

        # Run load test if requested
        if args.load_test:
            await runner.run_load_test(session, args.load_iterations)

        # Print report
        runner.print_report()


if __name__ == "__main__":
    asyncio.run(main())
