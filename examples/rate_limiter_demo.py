"""
Rate Limiter Demo

This script demonstrates the rate limiting and retry logic functionality.
"""

import asyncio
import logging
from src.connector.rate_limiter import (
    JiraApiClient,
    RateLimiter,
    calculate_backoff_with_jitter
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


async def demo_backoff_calculation():
    """Demonstrate exponential backoff with jitter."""
    print("\n=== Exponential Backoff with Jitter Demo ===")
    print("Calculating backoff delays for 5 retry attempts:\n")
    
    for attempt in range(5):
        delay = calculate_backoff_with_jitter(attempt, base_delay=1.0, max_delay=60.0)
        print(f"Attempt {attempt + 1}: {delay:.2f}s delay")


async def demo_rate_limiter():
    """Demonstrate rate limiter functionality."""
    print("\n=== Rate Limiter Demo ===")
    
    limiter = RateLimiter()
    
    # Simulate receiving rate limit headers
    print("\nSimulating rate limit headers from JIRA API:")
    headers = {
        'X-RateLimit-Remaining': '100',
        'X-RateLimit-Reset': str(int(asyncio.get_event_loop().time()) + 3600)
    }
    
    limiter.update_from_headers(headers)
    print(f"  Remaining requests: {limiter._remaining_requests}")
    print(f"  Reset time: {limiter._reset_time}")
    
    # Simulate low rate limit
    print("\nSimulating low rate limit (5 remaining):")
    headers_low = {
        'X-RateLimit-Remaining': '5',
        'X-RateLimit-Reset': str(int(asyncio.get_event_loop().time()) + 10)
    }
    
    limiter.update_from_headers(headers_low)
    print(f"  Remaining requests: {limiter._remaining_requests}")
    print("  Rate limiter would wait before next request")


async def demo_jira_api_client():
    """Demonstrate JiraApiClient initialization."""
    print("\n=== JIRA API Client Demo ===")
    
    client = JiraApiClient(
        base_url='https://test.atlassian.net',
        timeout=30,
        max_retries=3,
        verify_tls=True
    )
    
    print(f"\nClient Configuration:")
    print(f"  Base URL: {client.base_url}")
    print(f"  Timeout: {client.timeout}s")
    print(f"  Max Retries: {client.max_retries}")
    print(f"  Rate Limiter: {type(client.rate_limiter).__name__}")
    
    await client.close()
    print("\nClient closed successfully")


async def main():
    """Run all demos."""
    print("=" * 60)
    print("JIRA Connector Rate Limiting & Retry Logic Demo")
    print("=" * 60)
    
    await demo_backoff_calculation()
    await demo_rate_limiter()
    await demo_jira_api_client()
    
    print("\n" + "=" * 60)
    print("Demo completed successfully!")
    print("=" * 60)


if __name__ == '__main__':
    asyncio.run(main())
