"""
JIRA API Rate Limiting and Retry Logic Module

This module provides rate limiting, exponential backoff, and retry logic
for JIRA API requests to handle rate limits and transient errors gracefully.
"""

import asyncio
import logging
import random
from typing import Callable, Any, Optional, Dict
from functools import wraps
from datetime import datetime, timedelta
import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
    RetryError
)

logger = logging.getLogger(__name__)


class RateLimitExceeded(Exception):
    """Exception raised when rate limit is exceeded."""
    
    def __init__(self, retry_after: Optional[int] = None):
        self.retry_after = retry_after
        super().__init__(f"Rate limit exceeded. Retry after: {retry_after}s")


class RateLimiter:
    """
    Rate limiter for JIRA API requests.
    
    Tracks rate limit headers from Atlassian and enforces limits.
    """
    
    def __init__(self):
        """Initialize the rate limiter."""
        self._remaining_requests: Optional[int] = None
        self._reset_time: Optional[datetime] = None
        self._lock = asyncio.Lock()
    
    def update_from_headers(self, headers: Dict[str, str]) -> None:
        """
        Update rate limit state from response headers.
        
        Args:
            headers: HTTP response headers from JIRA API
        """
        # Atlassian uses X-RateLimit-* headers
        remaining = headers.get('X-RateLimit-Remaining')
        reset = headers.get('X-RateLimit-Reset')
        
        if remaining is not None:
            try:
                self._remaining_requests = int(remaining)
            except ValueError:
                logger.warning(f"Invalid X-RateLimit-Remaining header: {remaining}")
        
        if reset is not None:
            try:
                # Reset time is typically Unix timestamp
                reset_timestamp = int(reset)
                self._reset_time = datetime.fromtimestamp(reset_timestamp)
            except ValueError:
                logger.warning(f"Invalid X-RateLimit-Reset header: {reset}")
    
    async def wait_if_needed(self) -> None:
        """
        Wait if rate limit is close to being exceeded.
        
        This is a proactive measure to avoid hitting rate limits.
        """
        async with self._lock:
            if self._remaining_requests is not None and self._remaining_requests < 10:
                if self._reset_time and self._reset_time > datetime.now():
                    wait_seconds = (self._reset_time - datetime.now()).total_seconds()
                    if wait_seconds > 0:
                        logger.warning(
                            f"Rate limit low ({self._remaining_requests} remaining). "
                            f"Waiting {wait_seconds:.1f}s until reset."
                        )
                        await asyncio.sleep(wait_seconds)
                        # Reset counters after waiting
                        self._remaining_requests = None
                        self._reset_time = None


def calculate_backoff_with_jitter(attempt: int, base_delay: float = 1.0, max_delay: float = 60.0) -> float:
    """
    Calculate exponential backoff delay with jitter.
    
    Args:
        attempt: Current attempt number (0-indexed)
        base_delay: Base delay in seconds
        max_delay: Maximum delay in seconds
    
    Returns:
        Delay in seconds with jitter applied
    """
    # Exponential backoff: base_delay * 2^attempt
    delay = min(base_delay * (2 ** attempt), max_delay)
    
    # Add jitter: random value between 0 and delay
    jitter = random.uniform(0, delay * 0.3)  # 30% jitter
    
    return delay + jitter


async def handle_rate_limit_response(response: httpx.Response, attempt: int) -> None:
    """
    Handle 429 rate limit response with exponential backoff.
    
    Args:
        response: HTTP response with 429 status
        attempt: Current attempt number
    
    Raises:
        RateLimitExceeded: After max retries
    """
    # Check for Retry-After header
    retry_after = response.headers.get('Retry-After')
    
    if retry_after:
        try:
            # Retry-After can be seconds or HTTP date
            wait_seconds = int(retry_after)
        except ValueError:
            # If not an integer, use exponential backoff
            wait_seconds = calculate_backoff_with_jitter(attempt)
    else:
        wait_seconds = calculate_backoff_with_jitter(attempt)
    
    logger.warning(
        f"Rate limit exceeded (429). Attempt {attempt + 1}. "
        f"Waiting {wait_seconds:.1f}s before retry."
    )
    
    await asyncio.sleep(wait_seconds)


def rate_limited_request(max_retries: int = 3):
    """
    Decorator for rate-limited JIRA API requests.
    
    Handles:
    - 429 rate limit responses with exponential backoff and jitter
    - 5xx server errors with retry logic
    - Rate limit header tracking
    
    Args:
        max_retries: Maximum number of retry attempts
    
    Returns:
        Decorated async function
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            rate_limiter = kwargs.get('rate_limiter')
            
            # Wait if we're close to rate limit
            if rate_limiter:
                await rate_limiter.wait_if_needed()
            
            last_exception = None
            
            for attempt in range(max_retries):
                try:
                    result = await func(*args, **kwargs)
                    
                    # If result is an httpx.Response, update rate limiter
                    if isinstance(result, httpx.Response) and rate_limiter:
                        rate_limiter.update_from_headers(dict(result.headers))
                    
                    return result
                    
                except httpx.HTTPStatusError as e:
                    last_exception = e
                    
                    # Handle 429 rate limit
                    if e.response.status_code == 429:
                        if attempt < max_retries - 1:
                            await handle_rate_limit_response(e.response, attempt)
                            continue
                        else:
                            logger.error(
                                f"Rate limit exceeded after {max_retries} attempts. "
                                f"URL: {e.request.url}"
                            )
                            raise RateLimitExceeded()
                    
                    # Handle 5xx server errors
                    elif 500 <= e.response.status_code < 600:
                        if attempt < max_retries - 1:
                            wait_seconds = calculate_backoff_with_jitter(attempt)
                            logger.warning(
                                f"Server error {e.response.status_code}. Attempt {attempt + 1}. "
                                f"Waiting {wait_seconds:.1f}s before retry. URL: {e.request.url}"
                            )
                            await asyncio.sleep(wait_seconds)
                            continue
                        else:
                            logger.error(
                                f"Server error {e.response.status_code} after {max_retries} attempts. "
                                f"URL: {e.request.url}"
                            )
                            raise
                    
                    # For other HTTP errors (4xx except 429), don't retry
                    else:
                        logger.error(
                            f"HTTP error {e.response.status_code}. No retry. "
                            f"URL: {e.request.url}"
                        )
                        raise
                
                except (httpx.RequestError, httpx.TimeoutException) as e:
                    last_exception = e
                    
                    if attempt < max_retries - 1:
                        wait_seconds = calculate_backoff_with_jitter(attempt)
                        logger.warning(
                            f"Network error: {type(e).__name__}. Attempt {attempt + 1}. "
                            f"Waiting {wait_seconds:.1f}s before retry."
                        )
                        await asyncio.sleep(wait_seconds)
                        continue
                    else:
                        logger.error(
                            f"Network error after {max_retries} attempts: {type(e).__name__}"
                        )
                        raise
            
            # If we exhausted all retries
            if last_exception:
                raise last_exception
            
            # This should never happen, but just in case
            raise RuntimeError("Unexpected error in rate_limited_request")
        
        return wrapper
    return decorator


class JiraApiClient:
    """
    HTTP client for JIRA API with rate limiting and retry logic.
    
    This client wraps httpx.AsyncClient and adds:
    - Rate limiting based on Atlassian headers
    - Exponential backoff with jitter for 429 responses
    - Retry logic for 5xx errors
    - Timeout handling
    """
    
    def __init__(
        self,
        base_url: str,
        timeout: int = 30,
        max_retries: int = 3,
        verify_tls: bool = True
    ):
        """
        Initialize the JIRA API client.
        
        Args:
            base_url: Base URL for JIRA instance
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
            verify_tls: Whether to verify TLS certificates
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.max_retries = max_retries
        self.rate_limiter = RateLimiter()
        
        # Create httpx client with timeout
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout),
            verify=verify_tls,
            follow_redirects=True
        )
    
    async def close(self) -> None:
        """Close the HTTP client."""
        await self._client.aclose()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    @rate_limited_request(max_retries=3)
    async def get(
        self,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        rate_limiter: Optional[RateLimiter] = None
    ) -> httpx.Response:
        """
        Make a GET request to JIRA API.
        
        Args:
            path: API path (will be appended to base_url)
            headers: HTTP headers
            params: Query parameters
            rate_limiter: Rate limiter instance (injected by decorator)
        
        Returns:
            HTTP response
        
        Raises:
            httpx.HTTPStatusError: For HTTP errors
            httpx.RequestError: For network errors
        """
        url = f"{self.base_url}{path}"
        
        logger.debug(f"GET {url}")
        
        response = await self._client.get(
            url,
            headers=headers,
            params=params
        )
        
        # Raise for HTTP errors (4xx, 5xx)
        response.raise_for_status()
        
        return response
    
    @rate_limited_request(max_retries=3)
    async def post(
        self,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        json: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        rate_limiter: Optional[RateLimiter] = None
    ) -> httpx.Response:
        """
        Make a POST request to JIRA API.
        
        Args:
            path: API path (will be appended to base_url)
            headers: HTTP headers
            json: JSON body
            data: Form data
            rate_limiter: Rate limiter instance (injected by decorator)
        
        Returns:
            HTTP response
        
        Raises:
            httpx.HTTPStatusError: For HTTP errors
            httpx.RequestError: For network errors
        """
        url = f"{self.base_url}{path}"
        
        logger.debug(f"POST {url}")
        
        response = await self._client.post(
            url,
            headers=headers,
            json=json,
            data=data
        )
        
        # Raise for HTTP errors (4xx, 5xx)
        response.raise_for_status()
        
        return response
