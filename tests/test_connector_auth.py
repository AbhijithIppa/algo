"""
Unit tests for JIRA connector authentication module.
"""

import pytest
import httpx
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch, MagicMock
from src.connector.config import ConnectorConfig, Credentials
from src.connector.auth import JiraAuthenticator


@pytest.fixture
def api_token_config():
    """Fixture for API token configuration."""
    return ConnectorConfig(
        jira_base_url="https://test.atlassian.net",
        auth_type="api_token",
        credentials=Credentials(
            api_token="test_api_token",
            email="test@example.com"
        ),
        projects=["PROJ1"],
        webhook_secret="webhook_secret"
    )


@pytest.fixture
def oauth2_config():
    """Fixture for OAuth2 configuration."""
    return ConnectorConfig(
        jira_base_url="https://test.atlassian.net",
        auth_type="oauth2",
        credentials=Credentials(
            client_id="test_client_id",
            client_secret="test_client_secret"
        ),
        projects=["PROJ1"],
        webhook_secret="webhook_secret"
    )


class TestJiraAuthenticator:
    """Tests for JiraAuthenticator class."""
    
    @pytest.mark.asyncio
    async def test_api_token_auth_headers(self, api_token_config):
        """Test getting auth headers with API token."""
        authenticator = JiraAuthenticator(api_token_config)
        headers = await authenticator.get_auth_headers()
        
        assert 'Authorization' in headers
        # API token auth uses Basic authentication with email:token
        assert headers['Authorization'].startswith('Basic ')
        assert headers['Content-Type'] == 'application/json'
        assert headers['Accept'] == 'application/json'
    
    @pytest.mark.asyncio
    async def test_api_token_missing_raises_error(self):
        """Test that missing API token raises error."""
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(),
            projects=["PROJ1"],
            webhook_secret="webhook_secret"
        )
        authenticator = JiraAuthenticator(config)
        
        with pytest.raises(ValueError, match="API token not configured"):
            await authenticator.get_auth_headers()
    
    @pytest.mark.asyncio
    async def test_oauth2_auth_headers_with_valid_token(self, oauth2_config):
        """Test getting OAuth2 headers when token is already valid."""
        authenticator = JiraAuthenticator(oauth2_config)
        
        # Set a valid token
        authenticator._access_token = "valid_token"
        authenticator._token_expiry = datetime.now() + timedelta(hours=1)
        
        headers = await authenticator.get_auth_headers()
        
        assert 'Authorization' in headers
        assert headers['Authorization'] == 'Bearer valid_token'
        assert headers['Content-Type'] == 'application/json'
    
    @pytest.mark.asyncio
    async def test_oauth2_auth_refreshes_expired_token(self, oauth2_config):
        """Test that OAuth2 refreshes expired token."""
        authenticator = JiraAuthenticator(oauth2_config)
        
        # Set an expired token
        authenticator._access_token = "expired_token"
        authenticator._token_expiry = datetime.now() - timedelta(hours=1)
        
        # Mock the token refresh
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'access_token': 'new_token',
            'expires_in': 3600
        }
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            headers = await authenticator.get_auth_headers()
            
            assert headers['Authorization'] == 'Bearer new_token'
            assert authenticator._access_token == 'new_token'
    
    @pytest.mark.asyncio
    async def test_oauth2_refresh_token_success(self, oauth2_config):
        """Test successful OAuth2 token refresh."""
        authenticator = JiraAuthenticator(oauth2_config)
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'access_token': 'new_access_token',
            'expires_in': 3600
        }
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            await authenticator._refresh_oauth2_token()
            
            assert authenticator._access_token == 'new_access_token'
            assert authenticator._token_expiry is not None
            # Token should expire in ~55 minutes (3600s - 300s buffer)
            time_until_expiry = (authenticator._token_expiry - datetime.now()).total_seconds()
            assert 3200 < time_until_expiry < 3400
    
    @pytest.mark.asyncio
    async def test_oauth2_refresh_token_failure(self, oauth2_config):
        """Test OAuth2 token refresh failure."""
        authenticator = JiraAuthenticator(oauth2_config)
        
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )
            
            with pytest.raises(ValueError, match="Failed to obtain OAuth2 token"):
                await authenticator._refresh_oauth2_token()
    
    @pytest.mark.asyncio
    async def test_oauth2_refresh_network_error(self, oauth2_config):
        """Test OAuth2 token refresh with network error."""
        authenticator = JiraAuthenticator(oauth2_config)
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=httpx.RequestError("Network error")
            )
            
            with pytest.raises(ValueError, match="Network error obtaining OAuth2 token"):
                await authenticator._refresh_oauth2_token()
    
    @pytest.mark.asyncio
    async def test_health_check_success(self, api_token_config):
        """Test successful health check."""
        authenticator = JiraAuthenticator(api_token_config)
        
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'displayName': 'Test User',
            'accountId': 'test_account_id'
        }
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            result = await authenticator.health_check()
            
            assert result['status'] == 'healthy'
            assert result['authenticated'] is True
            assert result['user'] == 'Test User'
            assert result['account_id'] == 'test_account_id'
            assert result['jira_url'] == 'https://test.atlassian.net'
    
    @pytest.mark.asyncio
    async def test_health_check_authentication_failure(self, api_token_config):
        """Test health check with authentication failure."""
        authenticator = JiraAuthenticator(api_token_config)
        
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                return_value=mock_response
            )
            
            result = await authenticator.health_check()
            
            assert result['status'] == 'unhealthy'
            assert result['authenticated'] is False
            assert 'HTTP 401' in result['error']
    
    @pytest.mark.asyncio
    async def test_health_check_network_error(self, api_token_config):
        """Test health check with network error."""
        authenticator = JiraAuthenticator(api_token_config)
        
        with patch('httpx.AsyncClient') as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(
                side_effect=httpx.RequestError("Connection failed")
            )
            
            result = await authenticator.health_check()
            
            assert result['status'] == 'unhealthy'
            assert result['authenticated'] is False
            assert 'Network error' in result['error']
    
    @pytest.mark.asyncio
    async def test_unsupported_auth_type_raises_error(self):
        """Test that unsupported auth type raises error."""
        # Create a config with invalid auth type by bypassing validation
        config = ConnectorConfig(
            jira_base_url="https://test.atlassian.net",
            auth_type="api_token",
            credentials=Credentials(api_token="token"),
            projects=["PROJ1"],
            webhook_secret="secret"
        )
        # Manually change to invalid type
        config.auth_type = "invalid"  # type: ignore
        
        authenticator = JiraAuthenticator(config)
        
        with pytest.raises(ValueError, match="Unsupported auth type"):
            await authenticator.get_auth_headers()
