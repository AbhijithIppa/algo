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
