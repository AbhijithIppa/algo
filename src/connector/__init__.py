"""
JIRA Connector Package

This package provides functionality for connecting to JIRA, authenticating,
and fetching issue data.
"""

from .config import ConnectorConfig, Credentials, load_config_from_env
from .auth import JiraAuthenticator
from .rate_limiter import (
    RateLimiter,
    RateLimitExceeded,
    JiraApiClient,
    rate_limited_request,
    calculate_backoff_with_jitter,
    handle_rate_limit_response
)
from .client import JiraClient

__all__ = [
    'ConnectorConfig',
    'Credentials',
    'load_config_from_env',
    'JiraAuthenticator',
    'RateLimiter',
    'RateLimitExceeded',
    'JiraApiClient',
    'rate_limited_request',
    'calculate_backoff_with_jitter',
    'handle_rate_limit_response',
    'JiraClient',
]
