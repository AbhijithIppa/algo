# Rate Limiting and Retry Logic

This document describes the rate limiting and retry logic implementation for the JIRA connector.

## Overview

The rate limiting module (`rate_limiter.py`) provides comprehensive handling of API rate limits, retries, and error recovery for JIRA API requests.

## Features

### 1. Rate Limiter (`RateLimiter`)

Tracks and respects Atlassian rate limit headers:
- Monitors `X-RateLimit-Remaining` header
- Tracks `X-RateLimit-Reset` timestamp
- Proactively waits when rate limit is low (< 10 requests remaining)

### 2. Exponential Backoff with Jitter

The `calculate_backoff_with_jitter()` function implements:
- Exponential backoff: `base_delay * 2^attempt`
- Random jitter (30% of delay) to prevent thundering herd
- Configurable max delay (default: 60s)

### 3. Rate Limited Request Decorator

The `@rate_limited_request` decorator provides:
- Automatic retry for 429 (rate limit) responses
- Automatic retry for 5xx server errors
- Exponential backoff with jitter
- Configurable max retry attempts
- No retry for 4xx client errors (except 429)

### 4. JIRA API Client (`JiraApiClient`)

A high-level HTTP client that wraps `httpx.AsyncClient` with:
- Built-in rate limiting
- Configurable timeout (default: 30s)
- TLS verification
- Automatic retry logic
- Rate limit header tracking

## Usage Examples

### Basic Usage

```python
from src.connector.rate_limiter import JiraApiClient

async def fetch_issue(issue_key: str):
    async with JiraApiClient(
        base_url='https://your-domain.atlassian.net',
        timeout=30,
        max_retries=3
    ) as client:
        response = await client.get(
            f'/rest/api/3/issue/{issue_key}',
            headers={'Authorization': 'Bearer YOUR_TOKEN'}
        )
        return response.json()
```

### Using the Decorator

```python
from src.connector.rate_limiter import rate_limited_request
import httpx

@rate_limited_request(max_retries=3)
async def custom_api_call(url: str, rate_limiter=None):
    async with httpx.AsyncClient() as client:
        response = await client.get(url)
        response.raise_for_status()
        return response
```

### Manual Rate Limiter

```python
from src.connector.rate_limiter import RateLimiter

limiter = RateLimiter()

# Update from response headers
limiter.update_from_headers(response.headers)

# Wait if needed before next request
await limiter.wait_if_needed()
```

## Error Handling

### 429 Rate Limit Exceeded
- Automatically retries with exponential backoff
- Respects `Retry-After` header if present
- Raises `RateLimitExceeded` after max retries

### 5xx Server Errors
- Automatically retries with exponential backoff
- Logs warning for each retry attempt
- Raises original exception after max retries

### 4xx Client Errors
- No automatic retry (except 429)
- Logs error and raises immediately
- Indicates client-side issue (bad request, auth, etc.)

### Network Errors
- Automatically retries with exponential backoff
- Handles timeouts and connection errors
- Raises original exception after max retries

## Configuration

All components support configuration:

```python
client = JiraApiClient(
    base_url='https://your-domain.atlassian.net',
    timeout=30,           # Request timeout in seconds
    max_retries=3,        # Maximum retry attempts
    verify_tls=True       # TLS certificate verification
)
```

## Requirements Validation

This implementation satisfies the following requirements:

- **Requirement 5.1**: Exponential backoff with jitter for 429 responses ✅
- **Requirement 5.2**: Retry logic for 5xx errors with max retry count ✅
- **Requirement 5.3**: Respect Atlassian rate limit headers ✅
- **Requirement 5.4**: Comprehensive error logging ✅
- **Requirement 16.3**: TLS enforcement for all requests ✅

## Testing

Run the demo script to see the rate limiter in action:

```bash
PYTHONPATH=. python examples/rate_limiter_demo.py
```

Run unit tests:

```bash
pytest tests/test_connector_*.py -v
```

## Architecture

```
┌─────────────────────────────────────────┐
│         JiraApiClient                   │
│  - Wraps httpx.AsyncClient              │
│  - Configurable timeout & retries       │
│  - TLS verification                     │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│    @rate_limited_request decorator      │
│  - Handles 429 & 5xx retries            │
│  - Exponential backoff with jitter      │
│  - Rate limit header tracking           │
└──────────────┬──────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────┐
│         RateLimiter                     │
│  - Tracks remaining requests            │
│  - Monitors reset time                  │
│  - Proactive waiting                    │
└─────────────────────────────────────────┘
```

## Best Practices

1. **Always use the JiraApiClient** for JIRA API requests
2. **Configure appropriate timeouts** based on your use case
3. **Monitor rate limit headers** in production
4. **Log all retry attempts** for debugging
5. **Use circuit breakers** for persistent failures (future enhancement)

## Future Enhancements

- Circuit breaker pattern for persistent failures
- Adaptive rate limiting based on response times
- Request queuing and batching
- Metrics collection for monitoring
