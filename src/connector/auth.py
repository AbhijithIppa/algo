"""
JIRA Authentication Module

This module handles authentication with JIRA using OAuth 2.0 or API tokens.
It provides methods to obtain and refresh access tokens.
"""

import httpx
import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from .config import ConnectorConfig

logger = logging.getLogger(__name__)


class JiraAuthenticator:
    """Handles authentication with JIRA API."""
    
    def __init__(self, config: ConnectorConfig):
        """
        Initialize the authenticator.
        
        Args:
            config: Connector configuration containing auth settings
        """
        self.config = config
        self._access_token: Optional[str] = None
        self._token_expiry: Optional[datetime] = None
        
    async def get_auth_headers(self) -> Dict[str, str]:
        """
        Get authentication headers for JIRA API requests.
        
        Returns:
            Dictionary of HTTP headers for authentication
            
        Raises:
            ValueError: If authentication fails
        """
        if self.config.auth_type == 'api_token':
            return self._get_api_token_headers()
        elif self.config.auth_type == 'oauth2':
            return await self._get_oauth2_headers()
        else:
            raise ValueError(f"Unsupported auth type: {self.config.auth_type}")
    
    def _get_api_token_headers(self) -> Dict[str, str]:
        """
        Get headers for API token authentication.
        
        Returns:
            Dictionary with Authorization header
        """
        if not self.config.credentials.api_token:
            raise ValueError("API token not configured")
        
        if not self.config.credentials.email:
            raise ValueError("Email not configured for API token authentication")
        
        # JIRA Cloud uses email + API token with Basic auth
        # Format: base64(email:api_token)
        import base64
        credentials = f"{self.config.credentials.email}:{self.config.credentials.api_token}"
        encoded_credentials = base64.b64encode(credentials.encode()).decode()
        
        return {
            'Authorization': f'Basic {encoded_credentials}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
    
    async def _get_oauth2_headers(self) -> Dict[str, str]:
        """
        Get headers for OAuth 2.0 authentication.
        
        Returns:
            Dictionary with Authorization header
            
        Raises:
            ValueError: If OAuth token cannot be obtained
        """
        # Check if we have a valid token
        if self._access_token and self._token_expiry:
            if datetime.now() < self._token_expiry:
                return {
                    'Authorization': f'Bearer {self._access_token}',
                    'Content-Type': 'application/json',
                    'Accept': 'application/json'
                }
        
        # Need to obtain a new token
        await self._refresh_oauth2_token()
        
        if not self._access_token:
            raise ValueError("Failed to obtain OAuth2 access token")
        
        return {
            'Authorization': f'Bearer {self._access_token}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
    
    async def _refresh_oauth2_token(self) -> None:
        """
        Refresh the OAuth 2.0 access token using client credentials flow.
        
        Raises:
            ValueError: If token refresh fails
        """
        if not self.config.credentials.client_id or not self.config.credentials.client_secret:
            raise ValueError("OAuth2 credentials not configured")
        
        # Atlassian OAuth 2.0 token endpoint
        token_url = 'https://auth.atlassian.com/oauth/token'
        
        # Prepare token request
        data = {
            'grant_type': 'client_credentials',
            'client_id': self.config.credentials.client_id,
            'client_secret': self.config.credentials.client_secret,
            'audience': 'api.atlassian.com'
        }
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    token_url,
                    data=data,
                    headers={'Content-Type': 'application/x-www-form-urlencoded'},
                    timeout=self.config.request_timeout_seconds
                )
                
                if response.status_code != 200:
                    logger.error(
                        f"OAuth2 token request failed: {response.status_code} - {response.text}"
                    )
                    raise ValueError(f"Failed to obtain OAuth2 token: {response.status_code}")
                
                token_data = response.json()
                self._access_token = token_data.get('access_token')
                expires_in = token_data.get('expires_in', 3600)  # Default 1 hour
                
                # Set expiry with 5 minute buffer
                self._token_expiry = datetime.now() + timedelta(seconds=expires_in - 300)
                
                logger.info("Successfully obtained OAuth2 access token")
                
        except httpx.RequestError as e:
            logger.error(f"Network error during OAuth2 token request: {e}")
            raise ValueError(f"Network error obtaining OAuth2 token: {e}")
    
    async def health_check(self) -> Dict[str, Any]:
        """
        Verify connectivity to JIRA by making a test API call.
        
        Returns:
            Dictionary with health check results
        """
        try:
            headers = await self.get_auth_headers()
            
            # Make a simple API call to verify connectivity
            async with httpx.AsyncClient(verify=True) as client:
                response = await client.get(
                    f"{self.config.jira_base_url}/rest/api/3/myself",
                    headers=headers,
                    timeout=self.config.request_timeout_seconds
                )
                
                if response.status_code == 200:
                    user_data = response.json()
                    return {
                        'status': 'healthy',
                        'authenticated': True,
                        'user': user_data.get('displayName', 'Unknown'),
                        'account_id': user_data.get('accountId'),
                        'jira_url': self.config.jira_base_url
                    }
                else:
                    logger.warning(
                        f"Health check failed: {response.status_code} - {response.text}"
                    )
                    return {
                        'status': 'unhealthy',
                        'authenticated': False,
                        'error': f"HTTP {response.status_code}",
                        'jira_url': self.config.jira_base_url
                    }
                    
        except httpx.RequestError as e:
            logger.error(f"Health check network error: {e}")
            return {
                'status': 'unhealthy',
                'authenticated': False,
                'error': f"Network error: {str(e)}",
                'jira_url': self.config.jira_base_url
            }
        except Exception as e:
            logger.error(f"Health check unexpected error: {e}")
            return {
                'status': 'unhealthy',
                'authenticated': False,
                'error': f"Unexpected error: {str(e)}",
                'jira_url': self.config.jira_base_url
            }
