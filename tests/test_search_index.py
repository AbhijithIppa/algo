"""
Unit tests for SearchIndex class.

Tests the OpenSearch index setup, mapping definition, and basic operations.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from src.search.search_index import SearchIndex
from opensearchpy import exceptions as opensearch_exceptions


class TestSearchIndex:
    """Test suite for SearchIndex class."""
    
    @patch('src.search.search_index.OpenSearch')
    def test_initialization(self, mock_opensearch):
        """Test SearchIndex initialization with default parameters."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = False
        mock_client.indices.create.return_value = {'acknowledged': True}
        
        search_index = SearchIndex(create_index=True)
        
        assert search_index.host == 'localhost'
        assert search_index.port == 9200
        assert search_index.index_name == 'jira_issues'
        mock_opensearch.assert_called_once()
        mock_client.indices.create.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_initialization_with_custom_params(self, mock_opensearch):
        """Test SearchIndex initialization with custom parameters."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = False
        mock_client.indices.create.return_value = {'acknowledged': True}
        
        search_index = SearchIndex(
            host='custom-host',
            port=9300,
            index_name='custom_index',
            create_index=True
        )
        
        assert search_index.host == 'custom-host'
        assert search_index.port == 9300
        assert search_index.index_name == 'custom_index'
    
    @patch('src.search.search_index.OpenSearch')
    def test_get_index_mapping(self, mock_opensearch):
        """Test that index mapping is properly defined."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        mapping = search_index.get_index_mapping()
        
        # Verify mapping structure
        assert 'mappings' in mapping
        assert 'properties' in mapping['mappings']
        
        properties = mapping['mappings']['properties']
        
        # Verify required fields exist
        assert 'issue_id' in properties
        assert 'project' in properties
        assert 'type' in properties
        assert 'summary' in properties
        assert 'description' in properties
        assert 'status' in properties
        assert 'created_at' in properties
        assert 'updated_at' in properties
        assert 'reporter' in properties
        assert 'assignee' in properties
        assert 'labels' in properties
        assert 'components' in properties
        assert 'priority' in properties
        assert 'resolution' in properties
        assert 'sprint_ids' in properties
        
        # Verify field types
        assert properties['issue_id']['type'] == 'keyword'
        assert properties['project']['type'] == 'keyword'
        assert properties['summary']['type'] == 'text'
        assert properties['description']['type'] == 'text'
        assert properties['status']['type'] == 'keyword'
        assert properties['created_at']['type'] == 'date'
        assert properties['updated_at']['type'] == 'date'
        assert properties['labels']['type'] == 'keyword'
        assert properties['sprint_ids']['type'] == 'integer'
        
        # Verify nested user objects
        assert 'properties' in properties['reporter']
        assert 'id' in properties['reporter']['properties']
        assert 'display_name' in properties['reporter']['properties']
        assert properties['reporter']['properties']['id']['type'] == 'keyword'
    
    @patch('src.search.search_index.OpenSearch')
    def test_create_index_if_not_exists_creates_new_index(self, mock_opensearch):
        """Test creating a new index when it doesn't exist."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = False
        mock_client.indices.create.return_value = {'acknowledged': True}
        
        search_index = SearchIndex(create_index=False)
        result = search_index.create_index_if_not_exists()
        
        assert result is True
        mock_client.indices.exists.assert_called_once_with(index='jira_issues')
        mock_client.indices.create.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_create_index_if_not_exists_skips_existing_index(self, mock_opensearch):
        """Test that existing index is not recreated."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = True
        
        search_index = SearchIndex(create_index=False)
        result = search_index.create_index_if_not_exists()
        
        assert result is False
        mock_client.indices.exists.assert_called_once_with(index='jira_issues')
        mock_client.indices.create.assert_not_called()
    
    @patch('src.search.search_index.OpenSearch')
    def test_create_index_handles_request_error(self, mock_opensearch):
        """Test error handling when index creation fails."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = False
        mock_client.indices.create.side_effect = opensearch_exceptions.RequestError(
            400, 'Bad Request', {}
        )
        
        search_index = SearchIndex(create_index=False)
        
        with pytest.raises(opensearch_exceptions.RequestError):
            search_index.create_index_if_not_exists()
    
    @patch('src.search.search_index.OpenSearch')
    def test_refresh(self, mock_opensearch):
        """Test index refresh operation."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.refresh.return_value = {'_shards': {'successful': 1}}
        
        search_index = SearchIndex(create_index=False)
        search_index.refresh()
        
        mock_client.indices.refresh.assert_called_once_with(index='jira_issues')
    
    @patch('src.search.search_index.OpenSearch')
    def test_refresh_handles_error(self, mock_opensearch):
        """Test error handling during index refresh."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.refresh.side_effect = opensearch_exceptions.OpenSearchException(
            'Refresh failed'
        )
        
        search_index = SearchIndex(create_index=False)
        
        with pytest.raises(opensearch_exceptions.OpenSearchException):
            search_index.refresh()
    
    @patch('src.search.search_index.OpenSearch')
    def test_delete_index(self, mock_opensearch):
        """Test index deletion."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = True
        mock_client.indices.delete.return_value = {'acknowledged': True}
        
        search_index = SearchIndex(create_index=False)
        result = search_index.delete_index()
        
        assert result is True
        mock_client.indices.delete.assert_called_once_with(index='jira_issues')
    
    @patch('src.search.search_index.OpenSearch')
    def test_delete_index_when_not_exists(self, mock_opensearch):
        """Test deleting non-existent index."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.indices.exists.return_value = False
        
        search_index = SearchIndex(create_index=False)
        result = search_index.delete_index()
        
        assert result is False
        mock_client.indices.delete.assert_not_called()
    
    @patch('src.search.search_index.OpenSearch')
    def test_health_check_success(self, mock_opensearch):
        """Test successful health check."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.cluster.health.return_value = {'status': 'green'}
        
        search_index = SearchIndex(create_index=False)
        result = search_index.health_check()
        
        assert result is True
        mock_client.cluster.health.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_health_check_failure(self, mock_opensearch):
        """Test health check when OpenSearch is unavailable."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.cluster.health.side_effect = Exception('Connection failed')
        
        search_index = SearchIndex(create_index=False)
        result = search_index.health_check()
        
        assert result is False
    
    @patch('src.search.search_index.OpenSearch')
    def test_close(self, mock_opensearch):
        """Test closing the OpenSearch client."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        search_index.close()
        
        mock_client.close.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_index_issue_success(self, mock_opensearch):
        """Test successful indexing of a single issue."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.index.return_value = {'result': 'created', '_id': 'PROJ-123'}
        
        search_index = SearchIndex(create_index=False)
        
        # Create mock issue
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        mock_issue.project = 'PROJ'
        mock_issue.type = 'Story'
        mock_issue.summary = 'Test issue'
        mock_issue.description = 'Test description'
        mock_issue.status = 'To Do'
        mock_issue.created_at = '2024-01-01T00:00:00'
        mock_issue.updated_at = '2024-01-02T00:00:00'
        mock_issue.reporter = Mock(id='user1', display_name='User 1', email='user1@example.com')
        mock_issue.assignee = Mock(id='user2', display_name='User 2', email='user2@example.com')
        mock_issue.labels = ['label1', 'label2']
        mock_issue.components = ['component1']
        mock_issue.priority = 'High'
        mock_issue.resolution = None
        mock_issue.sprint_history = []
        
        result = search_index.index_issue(mock_issue)
        
        assert result is True
        mock_client.index.assert_called_once()
        call_args = mock_client.index.call_args
        assert call_args[1]['index'] == 'jira_issues'
        assert call_args[1]['id'] == 'PROJ-123'
        assert 'body' in call_args[1]
    
    @patch('src.search.search_index.OpenSearch')
    def test_index_issue_with_circuit_breaker_open(self, mock_opensearch):
        """Test indexing when circuit breaker is open."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        
        # Open the circuit breaker by causing failures
        search_index.circuit_breaker._failure_count = search_index.circuit_breaker.fail_max
        search_index.circuit_breaker._state = 1  # Open state
        
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        mock_issue.project = 'PROJ'
        mock_issue.type = 'Story'
        mock_issue.summary = 'Test issue'
        mock_issue.description = 'Test description'
        mock_issue.status = 'To Do'
        mock_issue.created_at = '2024-01-01T00:00:00'
        mock_issue.updated_at = '2024-01-02T00:00:00'
        mock_issue.reporter = Mock(id='user1', display_name='User 1', email=None)
        mock_issue.assignee = None
        mock_issue.labels = []
        mock_issue.components = []
        mock_issue.priority = 'Medium'
        mock_issue.resolution = None
        mock_issue.sprint_history = []
        
        result = search_index.index_issue(mock_issue)
        
        assert result is False
        assert search_index.get_retry_queue_size() > 0
    
    @patch('src.search.search_index.OpenSearch')
    def test_index_issue_connection_error_with_retry(self, mock_opensearch):
        """Test indexing with connection error adds to retry queue."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.index.side_effect = opensearch_exceptions.ConnectionError(
            'N/A', 'Connection failed', Exception('Connection failed')
        )
        
        search_index = SearchIndex(create_index=False, max_retries=3)
        
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        mock_issue.project = 'PROJ'
        mock_issue.type = 'Story'
        mock_issue.summary = 'Test issue'
        mock_issue.description = 'Test description'
        mock_issue.status = 'To Do'
        mock_issue.created_at = '2024-01-01T00:00:00'
        mock_issue.updated_at = '2024-01-02T00:00:00'
        mock_issue.reporter = Mock(id='user1', display_name='User 1', email=None)
        mock_issue.assignee = None
        mock_issue.labels = []
        mock_issue.components = []
        mock_issue.priority = 'Medium'
        mock_issue.resolution = None
        mock_issue.sprint_history = []
        
        result = search_index.index_issue(mock_issue)
        
        assert result is False
        assert search_index.get_retry_queue_size() == 1
    
    @patch('src.search.search_index.OpenSearch')
    @patch('src.search.search_index.helpers')
    def test_bulk_index_issues_success(self, mock_helpers, mock_opensearch):
        """Test successful bulk indexing of multiple issues."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_helpers.bulk.return_value = (3, [])  # 3 successful, 0 errors
        
        search_index = SearchIndex(create_index=False)
        
        # Create mock issues
        issues = []
        for i in range(3):
            mock_issue = Mock()
            mock_issue.issue_id = f'PROJ-{i}'
            mock_issue.project = 'PROJ'
            mock_issue.type = 'Story'
            mock_issue.summary = f'Test issue {i}'
            mock_issue.description = f'Test description {i}'
            mock_issue.status = 'To Do'
            mock_issue.created_at = '2024-01-01T00:00:00'
            mock_issue.updated_at = '2024-01-02T00:00:00'
            mock_issue.reporter = Mock(id='user1', display_name='User 1', email=None)
            mock_issue.assignee = None
            mock_issue.labels = []
            mock_issue.components = []
            mock_issue.priority = 'Medium'
            mock_issue.resolution = None
            mock_issue.sprint_history = []
            issues.append(mock_issue)
        
        result = search_index.bulk_index_issues(issues)
        
        assert result['success'] == 3
        assert result['failed'] == 0
        mock_helpers.bulk.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    @patch('src.search.search_index.helpers')
    def test_bulk_index_issues_with_failures(self, mock_helpers, mock_opensearch):
        """Test bulk indexing with some failures."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        # Simulate 2 successful, 1 failed
        errors = [
            {'index': {'_id': 'PROJ-2', 'error': 'some error'}}
        ]
        mock_helpers.bulk.return_value = (2, errors)
        
        search_index = SearchIndex(create_index=False)
        
        # Create mock issues
        issues = []
        for i in range(3):
            mock_issue = Mock()
            mock_issue.issue_id = f'PROJ-{i}'
            mock_issue.project = 'PROJ'
            mock_issue.type = 'Story'
            mock_issue.summary = f'Test issue {i}'
            mock_issue.description = f'Test description {i}'
            mock_issue.status = 'To Do'
            mock_issue.created_at = '2024-01-01T00:00:00'
            mock_issue.updated_at = '2024-01-02T00:00:00'
            mock_issue.reporter = Mock(id='user1', display_name='User 1', email=None)
            mock_issue.assignee = None
            mock_issue.labels = []
            mock_issue.components = []
            mock_issue.priority = 'Medium'
            mock_issue.resolution = None
            mock_issue.sprint_history = []
            issues.append(mock_issue)
        
        result = search_index.bulk_index_issues(issues)
        
        assert result['success'] == 2
        assert result['failed'] == 1
        assert search_index.get_retry_queue_size() == 1
    
    @patch('src.search.search_index.OpenSearch')
    def test_bulk_index_issues_empty_list(self, mock_opensearch):
        """Test bulk indexing with empty list."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        result = search_index.bulk_index_issues([])
        
        assert result['success'] == 0
        assert result['failed'] == 0
    
    @patch('src.search.search_index.OpenSearch')
    def test_process_retry_queue(self, mock_opensearch):
        """Test processing items from retry queue."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.index.return_value = {'result': 'created'}
        
        search_index = SearchIndex(create_index=False)
        
        # Add items to retry queue
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        mock_issue.project = 'PROJ'
        mock_issue.type = 'Story'
        mock_issue.summary = 'Test issue'
        mock_issue.description = 'Test description'
        mock_issue.status = 'To Do'
        mock_issue.created_at = '2024-01-01T00:00:00'
        mock_issue.updated_at = '2024-01-02T00:00:00'
        mock_issue.reporter = Mock(id='user1', display_name='User 1', email=None)
        mock_issue.assignee = None
        mock_issue.labels = []
        mock_issue.components = []
        mock_issue.priority = 'Medium'
        mock_issue.resolution = None
        mock_issue.sprint_history = []
        
        search_index._add_to_retry_queue(mock_issue, 0)
        
        assert search_index.get_retry_queue_size() == 1
        
        result = search_index.process_retry_queue()
        
        assert result['processed'] == 1
        assert result['success'] == 1
        assert result['failed'] == 0
        assert search_index.get_retry_queue_size() == 0
    
    @patch('src.search.search_index.OpenSearch')
    def test_clear_retry_queue(self, mock_opensearch):
        """Test clearing the retry queue."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        
        # Add items to retry queue
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        
        search_index._add_to_retry_queue(mock_issue, 0)
        search_index._add_to_retry_queue(mock_issue, 0)
        
        assert search_index.get_retry_queue_size() == 2
        
        cleared = search_index.clear_retry_queue()
        
        assert cleared == 2
        assert search_index.get_retry_queue_size() == 0
    
    @patch('src.search.search_index.OpenSearch')
    def test_convert_issue_to_document_with_all_fields(self, mock_opensearch):
        """Test converting issue to document with all fields populated."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        
        # Create mock issue with all fields
        from datetime import datetime
        mock_issue = Mock()
        mock_issue.issue_id = 'PROJ-123'
        mock_issue.project = 'PROJ'
        mock_issue.type = 'Story'
        mock_issue.summary = 'Test issue'
        mock_issue.description = 'Test description'
        mock_issue.status = 'In Progress'
        mock_issue.created_at = datetime(2024, 1, 1)
        mock_issue.updated_at = datetime(2024, 1, 2)
        mock_issue.reporter = Mock(id='user1', display_name='User 1', email='user1@example.com')
        mock_issue.assignee = Mock(id='user2', display_name='User 2', email='user2@example.com')
        mock_issue.labels = ['label1', 'label2']
        mock_issue.components = ['component1']
        mock_issue.priority = 'High'
        mock_issue.resolution = 'Done'
        
        # Mock sprint history
        sprint_entry = Mock()
        sprint_entry.sprint_id = 42
        mock_issue.sprint_history = [sprint_entry]
        
        doc = search_index._convert_issue_to_document(mock_issue)
        
        assert doc['issue_id'] == 'PROJ-123'
        assert doc['project'] == 'PROJ'
        assert doc['type'] == 'Story'
        assert doc['summary'] == 'Test issue'
        assert doc['description'] == 'Test description'
        assert doc['status'] == 'In Progress'
        assert doc['priority'] == 'High'
        assert doc['resolution'] == 'Done'
        assert doc['labels'] == ['label1', 'label2']
        assert doc['components'] == ['component1']
        assert doc['sprint_ids'] == [42]
        assert 'reporter' in doc
        assert doc['reporter']['id'] == 'user1'
        assert 'assignee' in doc
        assert doc['assignee']['id'] == 'user2'
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_with_text_query(self, mock_opensearch):
        """Test full-text search on summary and description."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 2},
                'hits': [
                    {'_id': 'PROJ-1', '_source': {'summary': 'Test issue 1'}, '_score': 1.5},
                    {'_id': 'PROJ-2', '_source': {'summary': 'Test issue 2'}, '_score': 1.2}
                ]
            },
            'took': 10
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.search(query_text='test')
        
        assert result['hits']['total']['value'] == 2
        assert len(result['hits']['hits']) == 2
        mock_client.search.assert_called_once()
        
        # Verify query structure
        call_args = mock_client.search.call_args[1]
        assert 'body' in call_args
        assert 'query' in call_args['body']
        assert 'bool' in call_args['body']['query']
        assert 'must' in call_args['body']['query']['bool']
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_with_filters(self, mock_opensearch):
        """Test filtering by project, status, assignee, sprint, and labels."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 1},
                'hits': [
                    {'_id': 'PROJ-1', '_source': {'summary': 'Filtered issue'}, '_score': 1.0}
                ]
            },
            'took': 5
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.search(
            project='PROJ',
            status='In Progress',
            assignee_id='user123',
            sprint_id=42,
            labels=['bug', 'urgent']
        )
        
        assert result['hits']['total']['value'] == 1
        mock_client.search.assert_called_once()
        
        # Verify filter structure
        call_args = mock_client.search.call_args[1]
        query = call_args['body']['query']
        assert 'bool' in query
        assert 'filter' in query['bool']
        
        filters = query['bool']['filter']
        assert len(filters) == 6  # project, status, assignee, sprint, and 2 labels (each label is a separate filter)
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_with_text_and_filters(self, mock_opensearch):
        """Test combining full-text search with filters."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 1},
                'hits': [
                    {'_id': 'PROJ-1', '_source': {'summary': 'Bug in login'}, '_score': 2.0}
                ]
            },
            'took': 8
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.search(
            query_text='login bug',
            project='PROJ',
            status='To Do'
        )
        
        assert result['hits']['total']['value'] == 1
        mock_client.search.assert_called_once()
        
        # Verify both must and filter clauses exist
        call_args = mock_client.search.call_args[1]
        query = call_args['body']['query']
        assert 'bool' in query
        assert 'must' in query['bool']
        assert 'filter' in query['bool']
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_with_pagination(self, mock_opensearch):
        """Test pagination parameters."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 100},
                'hits': []
            },
            'took': 5
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.search(from_=20, size=10)
        
        # Verify pagination parameters
        call_args = mock_client.search.call_args[1]
        assert call_args['body']['from'] == 20
        assert call_args['body']['size'] == 10
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_by_text_convenience_method(self, mock_opensearch):
        """Test search_by_text convenience method."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 1},
                'hits': [{'_id': 'PROJ-1', '_source': {}, '_score': 1.0}]
            },
            'took': 5
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.search_by_text('test query', from_=0, size=20)
        
        assert result['hits']['total']['value'] == 1
        mock_client.search.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_filter_issues_convenience_method(self, mock_opensearch):
        """Test filter_issues convenience method."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.return_value = {
            'hits': {
                'total': {'value': 5},
                'hits': []
            },
            'took': 3
        }
        
        search_index = SearchIndex(create_index=False)
        result = search_index.filter_issues(
            project='PROJ',
            status='Done',
            from_=0,
            size=50
        )
        
        assert result['hits']['total']['value'] == 5
        mock_client.search.assert_called_once()
    
    @patch('src.search.search_index.OpenSearch')
    def test_count_issues(self, mock_opensearch):
        """Test counting issues without retrieving documents."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.count.return_value = {'count': 42}
        
        search_index = SearchIndex(create_index=False)
        count = search_index.count_issues(
            project='PROJ',
            status='In Progress'
        )
        
        assert count == 42
        mock_client.count.assert_called_once()
        
        # Verify count uses query
        call_args = mock_client.count.call_args[1]
        assert 'body' in call_args
        assert 'query' in call_args['body']
    
    @patch('src.search.search_index.OpenSearch')
    def test_build_search_query_with_text(self, mock_opensearch):
        """Test query builder with text search."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        query = search_index._build_search_query(query_text='test query')
        
        assert 'bool' in query
        assert 'must' in query['bool']
        assert len(query['bool']['must']) == 1
        assert 'multi_match' in query['bool']['must'][0]
        assert query['bool']['must'][0]['multi_match']['query'] == 'test query'
        assert 'summary^2' in query['bool']['must'][0]['multi_match']['fields']
        assert 'description' in query['bool']['must'][0]['multi_match']['fields']
    
    @patch('src.search.search_index.OpenSearch')
    def test_build_search_query_with_filters_only(self, mock_opensearch):
        """Test query builder with filters only (no text search)."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        query = search_index._build_search_query(
            project='PROJ',
            status='Done',
            assignee_id='user123'
        )
        
        assert 'bool' in query
        assert 'must' not in query['bool']  # No text search
        assert 'filter' in query['bool']
        assert len(query['bool']['filter']) == 3
    
    @patch('src.search.search_index.OpenSearch')
    def test_build_search_query_with_labels(self, mock_opensearch):
        """Test query builder with multiple labels."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        query = search_index._build_search_query(labels=['bug', 'urgent', 'frontend'])
        
        assert 'bool' in query
        assert 'filter' in query['bool']
        # Should have 3 term filters, one for each label
        assert len(query['bool']['filter']) == 3
        
        # Verify each label has its own term filter
        label_filters = [f for f in query['bool']['filter'] if 'term' in f and 'labels' in f['term']]
        assert len(label_filters) == 3
    
    @patch('src.search.search_index.OpenSearch')
    def test_build_search_query_match_all(self, mock_opensearch):
        """Test query builder with no conditions returns match_all."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        
        search_index = SearchIndex(create_index=False)
        query = search_index._build_search_query()
        
        assert 'match_all' in query
    
    @patch('src.search.search_index.OpenSearch')
    def test_search_handles_opensearch_exception(self, mock_opensearch):
        """Test search error handling."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.search.side_effect = opensearch_exceptions.OpenSearchException('Search failed')
        
        search_index = SearchIndex(create_index=False)
        
        with pytest.raises(opensearch_exceptions.OpenSearchException):
            search_index.search(query_text='test')
    
    @patch('src.search.search_index.OpenSearch')
    def test_count_issues_handles_exception(self, mock_opensearch):
        """Test count error handling."""
        mock_client = Mock()
        mock_opensearch.return_value = mock_client
        mock_client.count.side_effect = opensearch_exceptions.OpenSearchException('Count failed')
        
        search_index = SearchIndex(create_index=False)
        
        with pytest.raises(opensearch_exceptions.OpenSearchException):
            search_index.count_issues(project='PROJ')
