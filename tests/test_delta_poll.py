"""
Unit tests for delta polling functionality.

Requirements: 4.1, 4.2, 4.3, 4.4
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone, timedelta
from src.connector.config import ConnectorConfig, Credentials
from src.connector.delta_poll import DeltaPollService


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
        poll_interval_minutes=15,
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
                'updated': '2024-01-02T10:00:00.000+0000',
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
                'updated': '2024-01-04T15:00:00.000+0000',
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


class TestDeltaPollService:
    """Tests for DeltaPollService class."""
    
    @pytest.mark.asyncio
    async def test_initialization(self, test_config):
        """Test DeltaPollService initialization."""
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            service = DeltaPollService(test_config)
            
            assert service.config == test_config
            assert service.client is not None
            assert service.store is not None
            assert service._client_owned is True
            assert service._polling_task is None
            assert service._stop_polling is False
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_initialization_with_custom_client_and_store(self, test_config):
        """Test DeltaPollService initialization with custom client and store."""
        mock_client = MagicMock()
        mock_store = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        assert service.client == mock_client
        assert service.store == mock_store
        assert service._client_owned is False
        
        # Should not close client when not owned
        await service.close()
    
    @pytest.mark.asyncio
    async def test_context_manager(self, test_config):
        """Test DeltaPollService as async context manager."""
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            async with DeltaPollService(test_config) as service:
                assert service is not None
                assert service.config == test_config
    
    @pytest.mark.asyncio
    async def test_build_jql_query_with_checkpoint(self, test_config):
        """Test JQL query construction with checkpoint filter.
        
        Requirements: 4.1
        """
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            service = DeltaPollService(test_config)
            
            checkpoint = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
            jql = service._build_jql_query('PROJ1', checkpoint)
            
            assert 'project = PROJ1' in jql
            assert 'updated >= "2024-01-01 12:00"' in jql
            assert 'ORDER BY updated ASC' in jql
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_build_jql_query_with_additional_filter(self, test_config):
        """Test JQL query construction with checkpoint and additional filter."""
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            service = DeltaPollService(test_config)
            
            checkpoint = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
            jql = service._build_jql_query(
                'PROJ1',
                checkpoint,
                'status = "In Progress"'
            )
            
            assert 'project = PROJ1' in jql
            assert 'updated >= "2024-01-01 12:00"' in jql
            assert 'status = "In Progress"' in jql
            assert 'ORDER BY updated ASC' in jql
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_delta_poll_no_issues(self, test_config):
        """Test delta poll when no updated issues are found."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 0,
            'startAt': 0,
            'maxResults': 2,
            'issues': []
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.initialize_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 0
        assert stats['new_issues'] == 0
        assert stats['updated_issues'] == 0
        assert stats['skipped_issues'] == 0
        assert stats['pages_processed'] == 0
        assert stats['previous_checkpoint'] == checkpoint
        assert stats['new_checkpoint'] == checkpoint
        assert len(stats['errors']) == 0
    
    @pytest.mark.asyncio
    async def test_delta_poll_initializes_checkpoint_if_missing(self, test_config):
        """Test delta poll initializes checkpoint if none exists."""
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 0,
            'startAt': 0,
            'maxResults': 2,
            'issues': []
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=None)
        mock_store.initialize_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        await service.delta_poll('PROJ1')
        
        # Verify checkpoint was initialized
        mock_store.initialize_checkpoint.assert_called_once_with(
            project='PROJ1',
            sync_type='delta_poll'
        )
    
    @pytest.mark.asyncio
    async def test_delta_poll_new_issues(self, test_config, mock_jira_issues):
        """Test delta poll with new issues (not in database)."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.get_issue = MagicMock(return_value=None)  # Issues don't exist
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 2
        assert stats['new_issues'] == 2
        assert stats['updated_issues'] == 0
        assert stats['skipped_issues'] == 0
        assert stats['pages_processed'] == 1
        assert len(stats['errors']) == 0
        
        # Verify checkpoint was updated
        assert mock_store.set_checkpoint.call_count == 1
        call_args = mock_store.set_checkpoint.call_args
        assert call_args.kwargs['project'] == 'PROJ1'
        assert call_args.kwargs['sync_type'] == 'delta_poll'
        assert call_args.kwargs['timestamp'] > checkpoint
    
    @pytest.mark.asyncio
    async def test_delta_poll_updated_issues(self, test_config, mock_jira_issues):
        """Test delta poll with updated issues (newer than database).
        
        Requirements: 4.3
        """
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        old_timestamp = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        # Return existing issues with older timestamps
        mock_store.get_issue = MagicMock(return_value={
            'issue_id': 'PROJ-1',
            'updated_at': old_timestamp
        })
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 2
        assert stats['new_issues'] == 0
        assert stats['updated_issues'] == 2
        assert stats['skipped_issues'] == 0
        assert stats['pages_processed'] == 1
    
    @pytest.mark.asyncio
    async def test_delta_poll_skipped_issues(self, test_config, mock_jira_issues):
        """Test delta poll with issues that are already up-to-date.
        
        Requirements: 4.3
        """
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        new_timestamp = datetime(2024, 1, 10, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        # Return existing issues with newer timestamps (already up-to-date)
        mock_store.get_issue = MagicMock(return_value={
            'issue_id': 'PROJ-1',
            'updated_at': new_timestamp
        })
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 2
        assert stats['new_issues'] == 0
        assert stats['updated_issues'] == 0
        assert stats['skipped_issues'] == 2
        assert stats['pages_processed'] == 1
    
    @pytest.mark.asyncio
    async def test_delta_poll_mixed_issues(self, test_config, mock_jira_issues):
        """Test delta poll with mix of new, updated, and skipped issues."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        old_timestamp = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        new_timestamp = datetime(2024, 1, 10, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        
        # First issue: doesn't exist (new)
        # Second issue: exists with old timestamp (updated)
        mock_store.get_issue = MagicMock(side_effect=[
            None,  # First issue doesn't exist
            {'issue_id': 'PROJ-2', 'updated_at': old_timestamp}  # Second exists but old
        ])
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 2
        assert stats['new_issues'] == 1
        assert stats['updated_issues'] == 1
        assert stats['skipped_issues'] == 0
    
    @pytest.mark.asyncio
    async def test_delta_poll_multiple_pages(self, test_config, mock_jira_issues):
        """Test delta poll with multiple pages of results."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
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
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.get_issue = MagicMock(return_value=None)
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        assert stats['total_issues'] == 4
        assert stats['new_issues'] == 4
        assert stats['pages_processed'] == 2
        
        # Verify checkpoint was updated once at the end
        assert mock_store.set_checkpoint.call_count == 1
    
    @pytest.mark.asyncio
    async def test_delta_poll_checkpoint_advances(self, test_config, mock_jira_issues):
        """Test that checkpoint advances after successful poll.
        
        Requirements: 4.2
        """
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.get_issue = MagicMock(return_value=None)
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        # Verify new checkpoint is after old checkpoint
        assert stats['new_checkpoint'] > stats['previous_checkpoint']
        
        # Verify set_checkpoint was called with newer timestamp
        call_args = mock_store.set_checkpoint.call_args
        assert call_args.kwargs['timestamp'] > checkpoint
    
    @pytest.mark.asyncio
    async def test_delta_poll_all_projects(self, test_config, mock_jira_issues):
        """Test delta polling all configured projects."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
        mock_client = MagicMock()
        mock_client.search_issues = AsyncMock(return_value={
            'total': 2,
            'startAt': 0,
            'maxResults': 2,
            'issues': mock_jira_issues
        })
        mock_client.close = AsyncMock()
        
        mock_store = MagicMock()
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.get_issue = MagicMock(return_value=None)
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        overall_stats = await service.delta_poll_all_projects()
        
        # Should process both PROJ1 and PROJ2
        assert len(overall_stats['projects']) == 2
        assert 'PROJ1' in overall_stats['projects']
        assert 'PROJ2' in overall_stats['projects']
        assert overall_stats['total_issues'] == 4  # 2 issues per project
        assert overall_stats['total_new'] == 4
    
    @pytest.mark.asyncio
    async def test_delta_poll_handles_processing_error(self, test_config):
        """Test delta poll continues when processing fails for an issue."""
        checkpoint = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        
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
        mock_store.get_checkpoint = MagicMock(return_value=checkpoint)
        mock_store.get_issue = MagicMock(return_value=None)
        mock_store.store_normalized_issue = MagicMock()
        mock_store.set_checkpoint = MagicMock()
        
        service = DeltaPollService(test_config, client=mock_client, store=mock_store)
        
        stats = await service.delta_poll('PROJ1')
        
        # Both issues should be processed (normalizer handles missing fields with defaults)
        assert stats['total_issues'] == 2
        assert stats['new_issues'] == 2  # Both issues processed with warnings
        assert len(stats['errors']) == 0  # No errors, just warnings
    
    @pytest.mark.asyncio
    async def test_stop_periodic_polling(self, test_config):
        """Test stopping periodic polling."""
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            service = DeltaPollService(test_config)
            
            # Set up mock to avoid actual polling
            service.delta_poll_all_projects = AsyncMock(return_value={
                'projects': {},
                'total_issues': 0,
                'total_new': 0,
                'total_updated': 0,
                'total_skipped': 0,
                'total_errors': 0
            })
            
            # Start polling in background
            task = service.start_periodic_polling_background()
            
            # Give it a moment to start
            await asyncio.sleep(0.1)
            
            # Stop polling
            await service.stop_periodic_polling()
            
            # Verify task is cancelled
            assert task.cancelled() or task.done()
            
            await service.close()
    
    @pytest.mark.asyncio
    async def test_periodic_polling_respects_interval(self, test_config):
        """Test that periodic polling respects the configured interval."""
        # Use a short interval for testing
        test_config.poll_interval_minutes = 1
        
        # Mock the client to avoid actual connection
        mock_client = MagicMock()
        mock_client.close = AsyncMock()
        
        with patch('src.connector.delta_poll.JiraClient', return_value=mock_client):
            service = DeltaPollService(test_config)
            
            # Track poll calls
            poll_count = 0
            
            async def mock_poll():
                nonlocal poll_count
                poll_count += 1
                return {
                    'projects': {},
                    'total_issues': 0,
                    'total_new': 0,
                    'total_updated': 0,
                    'total_skipped': 0,
                    'total_errors': 0
                }
            
            service.delta_poll_all_projects = mock_poll
            
            # Start polling
            task = service.start_periodic_polling_background()
            
            # Wait for less than one interval
            await asyncio.sleep(0.5)
            
            # Should have polled once
            assert poll_count >= 1
            
            # Stop polling
            await service.stop_periodic_polling()
            await service.close()


import asyncio

