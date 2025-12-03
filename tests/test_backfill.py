"""
Unit tests for backfill functionality.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime
from src.connector.config import ConnectorConfig, Credentials
from src.connector.backfill import BackfillService
from src.normalizer.models import NormalizedIssue, User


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
        projects=["PROJ1", "PROJ2"],
        webhook_secret="webhook_secret",
        batch_size=2,  # Small batch size for testing
        max_retries=3,
        request_timeout_seconds=30
    )


@pytest.fixture
def mock_jira_issues():
    """Fixture for mock JIRA issues."""
    return [
        {
            'key': 'PROJ-1',
            'fields': {
                'project': {'key': 'PROJ1'},
                'issuetype': {'name': 'Story'},
                'summary': 'Test issue 1',
                'description': 'Description 1',
                'status': {'name': 'In Progress'},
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
                'labels': ['backend'],
                'components': [],
                'resolution': None
            },
            'changelog': {'histories': []},
            'comment': {'comments': []}
        },
        {
            'key': 'PROJ-2',
            'fields': {
                'project': {'key': 'PROJ1'},
                'issuetype': {'name': 'Bug'},
                'summary': 'Test issue 2',
                'description': 'Description 2',
                'status': {'name': 'Done'},
                'created': '2024-01-03T00:00:00.000+0000',
                'updated': '2024-01-04T00:00:00.000+0000',
                'reporter': {
                    'accountId': 'user1',
                    'displayName': 'User One'
                },
                'assignee': None,
                'priority': {'name': 'Medium'},
                'labels': [],
                'components': [],
                'resolution': {'name': 'Done'}
            },
            'changelog': {'histories': []},
            'comment': {'comments': []}
        }
    ]


class TestBackfillService:
    """Tests for BackfillService class."""
    
    @pytest.mark.asyncio
    async def test_initialization(self, test_config):
        """Test BackfillService initialization."""
        # Mock the JiraClient and AnalyticsStore to avoid real connections
        with patch('src.connector.backfill.JiraClient') as mock_client_class, \
             patch('src.connector.backfill.AnalyticsStore') as mock_store_class:
            
            mock_client = MagicMock()
            mock_client.close = AsyncMock()
            mock_client_class.return_value = mock_client
            
            mock_store = MagicMock()
            mock_store_class.return_value = mock_store
            
            service = BackfillService(test_config)
            
            assert service.config == test_config
            assert service.client is not None
            assert service.store is not None
            assert service._client_owned is True
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_initialization_with_custom_client_and_store(self, test_config):
        """Test BackfillService initialization with custom client and store."""
        mock_client = MagicMock()
        mock_store = MagicMock()
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        assert service.client == mock_client
        assert service.store == mock_store
        assert service._client_owned is False
        
        # Should not close client when not owned
        await service.close()
    
    @pytest.mark.asyncio
    async def test_context_manager(self, test_config):
        """Test BackfillService as async context manager."""
        with patch('src.connector.backfill.JiraClient') as mock_client_class, \
             patch('src.connector.backfill.AnalyticsStore') as mock_store_class:
            
            mock_client = MagicMock()
            mock_client.close = AsyncMock()
            mock_client_class.return_value = mock_client
            
            mock_store = MagicMock()
            mock_store_class.return_value = mock_store
            
            async with BackfillService(test_config) as service:
                assert service is not None
                assert service.config == test_config
    
    @pytest.mark.asyncio
    async def test_build_jql_query_basic(self, test_config):
        """Test JQL query construction."""
        with patch('src.connector.backfill.JiraClient') as mock_client_class, \
             patch('src.connector.backfill.AnalyticsStore') as mock_store_class:
            
            mock_client = MagicMock()
            mock_client.close = AsyncMock()
            mock_client_class.return_value = mock_client
            
            mock_store = MagicMock()
            mock_store_class.return_value = mock_store
            
            service = BackfillService(test_config)
            
            jql = service._build_jql_query('PROJ1')
            
            assert 'project = PROJ1' in jql
            assert 'ORDER BY updated ASC' in jql
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_build_jql_query_with_filter(self, test_config):
        """Test JQL query construction with additional filter."""
        with patch('src.connector.backfill.JiraClient') as mock_client_class, \
             patch('src.connector.backfill.AnalyticsStore') as mock_store_class:
            
            mock_client = MagicMock()
            mock_client.close = AsyncMock()
            mock_client_class.return_value = mock_client
            
            mock_store = MagicMock()
            mock_store_class.return_value = mock_store
            
            service = BackfillService(test_config)
            
            jql = service._build_jql_query('PROJ1', 'status = "In Progress"')
            
            assert 'project = PROJ1' in jql
            assert 'status = "In Progress"' in jql
            assert 'ORDER BY updated ASC' in jql
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_backfill_project_no_issues(self, test_config):
        """Test backfill when no issues are found."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 0,
            'startAt': 0,
            'maxResults': 2,
            'issues': []
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.backfill_project('PROJ1')
        
        assert stats['total_issues'] == 0
        assert stats['processed_issues'] == 0
        assert stats['pages_processed'] == 0
        assert len(stats['errors']) == 0
        
        # Verify checkpoint was initialized
        mock_store.initialize_checkpoint.assert_called_once_with(
            project='PROJ1',
            sync_type='backfill'
        )
    
    @pytest.mark.asyncio
    async def test_backfill_project_single_page(self, test_config, mock_jira_issues):
        """Test backfill with single page of results."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.backfill_project('PROJ1')
        
        assert stats['total_issues'] == 2
        assert stats['processed_issues'] == 2
        assert stats['pages_processed'] == 1
        assert len(stats['errors']) == 0
        assert stats['latest_checkpoint'] is not None
        
        # Verify checkpoint was updated
        assert mock_store.set_checkpoint.call_count == 1
    
    @pytest.mark.asyncio
    async def test_backfill_project_multiple_pages(self, test_config, mock_jira_issues):
        """Test backfill with multiple pages of results."""
        mock_client = MagicMock()
        
        # First call returns page 1
        # Second call returns page 2
        mock_client.search_issues = AsyncMock(side_effect=[
            {
                'total': 4,
                'startAt': 0,
                'maxResults': 2,
                'issues': mock_jira_issues[:2]
            },
            {
                'total': 4,
                'startAt': 2,
                'maxResults': 2,
                'issues': mock_jira_issues[:2]  # Reuse same issues for simplicity
            }
        ])
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.backfill_project('PROJ1')
        
        assert stats['total_issues'] == 4
        assert stats['processed_issues'] == 4
        assert stats['pages_processed'] == 2
        
        # Verify checkpoint was updated for each page
        assert mock_store.set_checkpoint.call_count == 2
    
    @pytest.mark.asyncio
    async def test_backfill_project_with_pagination_start(self, test_config, mock_jira_issues):
        """Test backfill starting from a specific offset."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 10,
            'startAt': 5,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.backfill_project('PROJ1', start_at=5)
        
        # Should process from offset 5 onwards
        assert stats['processed_issues'] > 0
        
        # Verify search was called with correct start_at
        first_call = mock_client.search_issues.call_args_list[0]
        assert first_call.kwargs['start_at'] == 5
    
    @pytest.mark.asyncio
    async def test_backfill_project_handles_normalization_error(self, test_config):
        """Test backfill continues when normalization fails for an issue."""
        # Create an invalid issue that will fail normalization
        invalid_issue = {
            'key': 'PROJ-INVALID',
            'fields': {}  # Missing required fields
        }
        
        valid_issue = {
            'key': 'PROJ-1',
            'fields': {
                'project': {'key': 'PROJ1'},
                'issuetype': {'name': 'Story'},
                'summary': 'Test issue',
                'description': 'Description',
                'status': {'name': 'Done'},
                'created': '2024-01-01T00:00:00.000+0000',
                'updated': '2024-01-02T00:00:00.000+0000',
                'reporter': {
                    'accountId': 'user1',
                    'displayName': 'User One'
                },
                'assignee': None,
                'priority': {'name': 'High'},
                'labels': [],
                'components': [],
                'resolution': {'name': 'Done'}
            },
            'changelog': {'histories': []},
            'comment': {'comments': []}
        }
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': [invalid_issue, valid_issue]
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.backfill_project('PROJ1')
        
        # Both issues should be processed (normalizer handles missing fields with defaults)
        assert stats['total_issues'] == 2
        assert stats['processed_issues'] == 2  # Both issues processed with warnings
        assert len(stats['errors']) == 0  # No errors, just warnings
    
    @pytest.mark.asyncio
    async def test_backfill_all_projects(self, test_config, mock_jira_issues):
        """Test backfilling all configured projects."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        overall_stats = await service.backfill_all_projects()
        
        # Should process both PROJ1 and PROJ2
        assert len(overall_stats['projects']) == 2
        assert 'PROJ1' in overall_stats['projects']
        assert 'PROJ2' in overall_stats['projects']
        assert overall_stats['total_issues'] == 4  # 2 issues per project
        assert overall_stats['total_processed'] == 4
    
    @pytest.mark.asyncio
    async def test_backfill_project_checkpoint_updates_after_each_page(
        self, test_config, mock_jira_issues
    ):
        """Test that checkpoint is updated after each page."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(side_effect=[
            {
                'total': 4,
                'startAt': 0,
                'maxResults': 2,
                'issues': mock_jira_issues[:2]
            },
            {
                'total': 4,
                'startAt': 2,
                'maxResults': 2,
                'issues': mock_jira_issues[:2]
            }
        ])
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.initialize_checkpoint = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        mock_store.transaction = MagicMock()
        mock_store.store_normalized_issue = MagicMock()
        
        # Mock transaction context manager
        mock_conn = MagicMock()
        mock_store.transaction.return_value.__enter__ = MagicMock(return_value=mock_conn)
        mock_store.transaction.return_value.__exit__ = MagicMock(return_value=False)
        
        service = BackfillService(test_config, client=mock_client, store=mock_store)
        
        await service.backfill_project('PROJ1')
        
        # Checkpoint should be updated after each page
        assert mock_store.set_checkpoint.call_count == 2
        
        # Verify checkpoint calls include metadata
        for call in mock_store.set_checkpoint.call_args_list:
            assert call.kwargs['project'] == 'PROJ1'
            assert call.kwargs['sync_type'] == 'backfill'
            assert 'metadata' in call.kwargs
            assert 'issues_processed' in call.kwargs['metadata']
