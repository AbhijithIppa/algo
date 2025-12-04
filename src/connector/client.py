"""
JIRA API Client Module

This module provides a high-level client for fetching issues from JIRA API.
It handles authentication, pagination, and error logging.
"""

import logging
from typing import Dict, Any, List, Optional
import httpx
from .config import ConnectorConfig
from .auth import JiraAuthenticator
from .rate_limiter import JiraApiClient

logger = logging.getLogger(__name__)


class JiraClient:
    """
    High-level client for JIRA API operations.
    
    Provides methods to fetch single issues and search issues with JQL.
    Handles authentication, rate limiting, and comprehensive error logging.
    """
    
    def __init__(self, config: ConnectorConfig):
        """
        Initialize the JIRA client.
        
        Args:
            config: Connector configuration
        """
        self.config = config
        self.authenticator = JiraAuthenticator(config)
        self.api_client = JiraApiClient(
            base_url=config.jira_base_url,
            timeout=config.request_timeout_seconds,
            max_retries=config.max_retries,
            verify_tls=True  # TLS enforcement as per requirement 16.3
        )
    
    async def close(self) -> None:
        """Close the HTTP client and release resources."""
        await self.api_client.close()
    
    async def __aenter__(self):
        """Async context manager entry."""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def fetch_issue(
        self,
        issue_key: str,
        expand: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Fetch a single issue from JIRA with optional expansions.
        
        Args:
            issue_key: JIRA issue key (e.g., "PROJ-123")
            expand: List of fields to expand (e.g., ["changelog", "renderedFields"])
        
        Returns:
            Dictionary containing the issue data
        
        Raises:
            httpx.HTTPStatusError: For HTTP errors (4xx, 5xx)
            httpx.RequestError: For network errors
        
        Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 16.3
        """
        if expand is None:
            expand = ["changelog"]
        
        try:
            # Get authentication headers
            headers = await self.authenticator.get_auth_headers()
            
            # Build query parameters
            params = {
                'expand': ','.join(expand)
            }
            
            # Make API request
            logger.info(f"Fetching issue: {issue_key} with expand={expand}")
            
            response = await self.api_client.get(
                path=f"/rest/api/3/issue/{issue_key}",
                headers=headers,
                params=params,
                rate_limiter=self.api_client.rate_limiter
            )
            
            issue_data = response.json()
            
            logger.info(
                f"Successfully fetched issue {issue_key}. "
                f"Status: {issue_data.get('fields', {}).get('status', {}).get('name', 'Unknown')}"
            )
            
            return issue_data
            
        except httpx.HTTPStatusError as e:
            # Comprehensive error logging with response codes and context
            logger.error(
                f"HTTP error fetching issue {issue_key}: "
                f"status={e.response.status_code}, "
                f"url={e.request.url}, "
                f"method={e.request.method}, "
                f"response_body={e.response.text[:500]}"
            )
            raise
        
        except httpx.RequestError as e:
            # Log network errors with context
            logger.error(
                f"Network error fetching issue {issue_key}: "
                f"error_type={type(e).__name__}, "
                f"error={str(e)}"
            )
            raise
        
        except Exception as e:
            # Log unexpected errors
            logger.error(
                f"Unexpected error fetching issue {issue_key}: "
                f"error_type={type(e).__name__}, "
                f"error={str(e)}"
            )
            raise
    
    async def search_issues(
        self,
        jql: str,
        start_at: int = 0,
        max_results: Optional[int] = None,
        expand: Optional[List[str]] = None,
        fields: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Search for issues using JQL with pagination support.
        
        Args:
            jql: JQL query string (e.g., "project = PROJ AND status = 'In Progress'")
            start_at: Starting index for pagination (0-based)
            max_results: Maximum number of results to return (defaults to config.batch_size)
            expand: List of fields to expand (e.g., ["changelog"])
            fields: List of fields to include (defaults to all fields)
        
        Returns:
            Dictionary containing:
                - issues: List of issue objects
                - total: Total number of matching issues
                - startAt: Starting index of this page
                - maxResults: Maximum results per page
        
        Raises:
            httpx.HTTPStatusError: For HTTP errors (4xx, 5xx)
            httpx.RequestError: For network errors
        
        Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 5.4, 16.3
        """
        if max_results is None:
            max_results = self.config.batch_size
        
        if expand is None:
            expand = ["changelog"]
        
        # Default fields to fetch (all core fields as per requirements)
        if fields is None:
            fields = [
                'project',
                'summary',
                'description',
                'status',
                'issuetype',
                'created',
                'updated',
                'reporter',
                'assignee',
                'watchers',
                'priority',
                'labels',
                'components',
                'resolution',
                'comment',
                'fixVersions',
                'issuelinks'
            ]
        
        try:
            # Get authentication headers
            headers = await self.authenticator.get_auth_headers()
            
            # Build query parameters
            params = {
                'jql': jql,
                'startAt': start_at,
                'maxResults': max_results,
                'expand': ','.join(expand),
                'fields': ','.join(fields)
            }
            
            # Make API request
            logger.info(
                f"Searching issues with JQL: '{jql}' "
                f"(startAt={start_at}, maxResults={max_results})"
            )
            
            response = await self.api_client.get(
                path="/rest/api/3/search/jql",
                headers=headers,
                params=params,
                rate_limiter=self.api_client.rate_limiter
            )
            
            search_results = response.json()
            
            total = search_results.get('total', 0)
            issues_count = len(search_results.get('issues', []))
            
            logger.info(
                f"Search completed: found {total} total issues, "
                f"returned {issues_count} in this page "
                f"(startAt={start_at})"
            )
            
            return search_results
            
        except httpx.HTTPStatusError as e:
            # Comprehensive error logging with response codes and context
            logger.error(
                f"HTTP error searching issues: "
                f"status={e.response.status_code}, "
                f"url={e.request.url}, "
                f"method={e.request.method}, "
                f"jql='{jql}', "
                f"startAt={start_at}, "
                f"maxResults={max_results}, "
                f"response_body={e.response.text[:500]}"
            )
            raise
        
        except httpx.RequestError as e:
            # Log network errors with context
            logger.error(
                f"Network error searching issues: "
                f"error_type={type(e).__name__}, "
                f"error={str(e)}, "
                f"jql='{jql}', "
                f"startAt={start_at}, "
                f"maxResults={max_results}"
            )
            raise
        
        except Exception as e:
            # Log unexpected errors
            logger.error(
                f"Unexpected error searching issues: "
                f"error_type={type(e).__name__}, "
                f"error={str(e)}, "
                f"jql='{jql}', "
                f"startAt={start_at}, "
                f"maxResults={max_results}"
            )
            raise
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Perform a health check to verify JIRA connectivity.
        
        Returns:
            Dictionary with health check results
        """
        return await self.authenticator.health_check()
