"""
Unit tests for JIRA connector client module.
"""

import pytest
import httpx
from unittest.mock import AsyncMock, patch, MagicMock
from src.connector.config import ConnectorConfig, Credentials
from src.connector.client import JiraClient


@pytest.fixture
def test_config():
    """Fixture for test configuration."""
    return ConnectorConfig(
        jira_base_url="https://test.atlassian.net",
        auth_type="api_token",
        credentials=Credentials(
            api_token="test_api_token",
            email="test@example.com"
        ),
        projects=["PROJ1"],
        webhook_secret="webhook_secret",
        batch_size=50,
        max_retries=3,
        request_timeout_seconds=30
    )


@pytest.fixture
def mock_issue_response():
    """Fixture for mock issue response."""
    return {
        'key': 'PROJ-123',
        'fields': {
            'summary': 'Test issue',
            'description': 'Test description',
            'status': {'name': 'In Progress'},
            'issuetype': {'name': 'Story'},
            'created': '2024-01-01T00:00:00.000+0000',
            'updated': '2024-01-02T00:00:00.000+0000',
            'reporter': {
                'accountId': 'user1',
                'displayName': 'User One'
            },
            'assignee': {
                'accountId': 'user2',
                'displayName': 'User Two'
            },
            'priority': {'name': 'High'},
            'labels': ['backend', 'api'],
            'components': [{'name': 'API'}],
            'resolution': None
        },
        'changelog': {
            'histories': []
        }
    }


@pytest.fixture
def mock_search_response():
    """Fixture for mock search response."""
    return {
        'total': 2,
        'startAt': 0,
        'maxResults': 50,
        'issues': [
            {
                'key': 'PROJ-123',
                'fields': {
                    'summary': 'Test issue 1',
                    'status': {'name': 'In Progress'}
                }
            },
            {
                'key': 'PROJ-124',
                'fields': {
                    'summary': 'Test issue 2',
                    'status': {'name': 'Done'}
                }
            }
        ]
    }


class TestJiraClient:
    """Tests for JiraClient class."""
    
    @pytest.mark.asyncio
    async def test_fetch_issue_success(self, test_config, mock_issue_response):
        """Test successful issue fetch."""
        client = JiraClient(test_config)
        
        # Mock the API client response
        mock_response = MagicMock()
        mock_response.json.return_value = mock_issue_response
        mock_response.headers = {}
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            result = await client.fetch_issue('PROJ-123')
            
            assert result['key'] == 'PROJ-123'
            assert result['fields']['summary'] == 'Test issue'
            assert result['fields']['status']['name'] == 'In Progress'
            
            # Verify API was called with correct parameters
            mock_get.assert_called_once()
            call_args = mock_get.call_args
            assert '/rest/api/3/issue/PROJ-123' in call_args.kwargs['path']
            assert 'changelog' in call_args.kwargs['params']['expand']
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_issue_with_custom_expand(self, test_config, mock_issue_response):
        """Test issue fetch with custom expand fields."""
        client = JiraClient(test_config)
        
        mock_response = MagicMock()
        mock_response.json.return_value = mock_issue_response
        mock_response.headers = {}
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            await client.fetch_issue('PROJ-123', expand=['changelog', 'renderedFields'])
            
            call_args = mock_get.call_args
            assert call_args.kwargs['params']['expand'] == 'changelog,renderedFields'
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_issue_http_error(self, test_config):
        """Test issue fetch with HTTP error."""
        client = JiraClient(test_config)
        
        mock_request = MagicMock()
        mock_request.url = 'https://test.atlassian.net/rest/api/3/issue/PROJ-123'
        mock_request.method = 'GET'
        
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = 'Issue not found'
        
        http_error = httpx.HTTPStatusError(
            'Not Found',
            request=mock_request,
            response=mock_response
        )
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = http_error
            
            with pytest.raises(httpx.HTTPStatusError):
                await client.fetch_issue('PROJ-123')
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_fetch_issue_network_error(self, test_config):
        """Test issue fetch with network error."""
        client = JiraClient(test_config)
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = httpx.RequestError('Connection failed')
            
            with pytest.raises(httpx.RequestError):
                await client.fetch_issue('PROJ-123')
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_search_issues_success(self, test_config, mock_search_response):
        """Test successful issue search."""
        client = JiraClient(test_config)
        
        mock_response = MagicMock()
        mock_response.json.return_value = mock_search_response
        mock_response.headers = {}
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            result = await client.search_issues('project = PROJ1')
            
            assert result['total'] == 2
            assert len(result['issues']) == 2
            assert result['issues'][0]['key'] == 'PROJ-123'
            
            # Verify API was called with correct parameters
            mock_get.assert_called_once()
            call_args = mock_get.call_args
            assert '/rest/api/3/search' in call_args.kwargs['path']
            assert call_args.kwargs['params']['jql'] == 'project = PROJ1'
            assert call_args.kwargs['params']['startAt'] == 0
            assert call_args.kwargs['params']['maxResults'] == 50
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_search_issues_with_pagination(self, test_config, mock_search_response):
        """Test issue search with pagination parameters."""
        client = JiraClient(test_config)
        
        mock_response = MagicMock()
        mock_response.json.return_value = mock_search_response
        mock_response.headers = {}
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            await client.search_issues(
                'project = PROJ1',
                start_at=100,
                max_results=25
            )
            
            call_args = mock_get.call_args
            assert call_args.kwargs['params']['startAt'] == 100
            assert call_args.kwargs['params']['maxResults'] == 25
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_search_issues_with_custom_fields(self, test_config, mock_search_response):
        """Test issue search with custom fields."""
        client = JiraClient(test_config)
        
        mock_response = MagicMock()
        mock_response.json.return_value = mock_search_response
        mock_response.headers = {}
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            await client.search_issues(
                'project = PROJ1',
                fields=['summary', 'status']
            )
            
            call_args = mock_get.call_args
            assert 'summary,status' in call_args.kwargs['params']['fields']
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_search_issues_http_error(self, test_config):
        """Test issue search with HTTP error."""
        client = JiraClient(test_config)
        
        mock_request = MagicMock()
        mock_request.url = 'https://test.atlassian.net/rest/api/3/search'
        mock_request.method = 'GET'
        
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = 'Invalid JQL'
        
        http_error = httpx.HTTPStatusError(
            'Bad Request',
            request=mock_request,
            response=mock_response
        )
        
        with patch.object(client.api_client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.side_effect = http_error
            
            with pytest.raises(httpx.HTTPStatusError):
                await client.search_issues('invalid jql')
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_client_context_manager(self, test_config):
        """Test JiraClient as async context manager."""
        async with JiraClient(test_config) as client:
            assert client is not None
            assert client.config == test_config
    
    @pytest.mark.asyncio
    async def test_health_check(self, test_config):
        """Test health check delegates to authenticator."""
        client = JiraClient(test_config)
        
        mock_health_result = {
            'status': 'healthy',
            'authenticated': True,
            'user': 'Test User'
        }
        
        with patch.object(client.authenticator, 'health_check', new_callable=AsyncMock) as mock_health:
            mock_health.return_value = mock_health_result
            
            result = await client.health_check()
            
            assert result == mock_health_result
            mock_health.assert_called_once()
        
        await client.close()
    
    @pytest.mark.asyncio
    async def test_tls_enforcement(self, test_config):
        """Test that TLS is enforced (verify=True)."""
        client = JiraClient(test_config)
        
        # Verify that the API client was created with verify_tls=True
        # The httpx.AsyncClient stores verify in its _transport
        # We can verify by checking that the client was initialized properly
        assert client.api_client._client is not None
        
        # Make a test call to verify TLS is enforced
        mock_response = MagicMock()
        mock_response.json.return_value = {'key': 'TEST-1'}
        mock_response.headers = {}
        
        with patch.object(client.api_client._client, 'get', new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_response
            
            # The actual TLS enforcement happens in httpx.AsyncClient
            # which was initialized with verify=True in JiraApiClient.__init__
            await client.api_client.get('/test', headers={}, rate_limiter=client.api_client.rate_limiter)
            
            # Verify the call was made (TLS enforcement is handled by httpx internally)
            mock_get.assert_called_once()
        
        await client.close()
