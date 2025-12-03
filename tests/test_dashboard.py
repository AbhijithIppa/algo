"""
Tests for dashboard query layer.

This module tests the DashboardQueries class for retrieving
aggregated metrics and KPIs.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, MagicMock, patch

from src.dashboard.queries import DashboardQueries, QueryTimeoutError
from src.storage.db import DatabaseConnection


@pytest.fixture
def mock_db():
    """Create a mock database connection."""
    db = Mock(spec=DatabaseConnection)
    db.execute_query = Mock(return_value=[])
    return db


@pytest.fixture
def dashboard_queries(mock_db):
    """Create a DashboardQueries instance with mock database."""
    return DashboardQueries(db=mock_db, query_timeout=5.0, cache_ttl=60)


class TestDashboardQueries:
    """Test suite for DashboardQueries class."""
    
    def test_initialization(self, mock_db):
        """Test DashboardQueries initialization."""
        dq = DashboardQueries(db=mock_db, query_timeout=10.0, cache_ttl=120)
        
        assert dq.db == mock_db
        assert dq.query_timeout == 10.0
        assert dq.cache_ttl == 120
        assert dq._cache == {}
    
    def test_cache_operations(self, dashboard_queries):
        """Test cache get/set operations."""
        # Test cache miss
        result = dashboard_queries._get_from_cache("test_key")
        assert result is None
        
        # Test cache set and hit
        dashboard_queries._set_cache("test_key", {"value": 42})
        result = dashboard_queries._get_from_cache("test_key")
        assert result == {"value": 42}
        
        # Test cache clear
        dashboard_queries.clear_cache()
        result = dashboard_queries._get_from_cache("test_key")
        assert result is None
    
    def test_get_top_row_metrics_basic(self, dashboard_queries, mock_db):
        """Test get_top_row_metrics with basic data."""
        # Mock database responses
        mock_db.execute_query.side_effect = [
            # Untriaged count query
            [{'untriaged_count': 5, 'avg_days_in_backlog': 10.5, 
              'missing_priority_count': 2, 'missing_labels_count': 3, 
              'missing_estimate_count': 1}],
            # Cycle time query
            [{'avg_cycle_hours': 48.5, 'issue_count': 10}],
            # Blocked hours query
            [{'total_blocked_hours': 24.0}],
            # Reopen rate query
            [{'reopened_count': 2, 'resolved_count': 20, 'reopen_rate_pct': 10.0}]
        ]
        
        result = dashboard_queries.get_top_row_metrics(project='TEST', window_days=30)
        
        assert result['untriaged_count'] == 5
        assert result['avg_cycle_time_hours'] == 48.5
        assert result['blocked_hours_per_week'] > 0
        assert result['reopen_rate_pct'] == 10.0
        assert 'window_start' in result
        assert 'window_end' in result
        assert result['filters']['project'] == 'TEST'
    
    def test_get_top_row_metrics_with_cache(self, dashboard_queries, mock_db):
        """Test that get_top_row_metrics uses cache."""
        # Mock database responses for first call
        mock_db.execute_query.side_effect = [
            [{'untriaged_count': 5, 'avg_days_in_backlog': 10.5, 
              'missing_priority_count': 2, 'missing_labels_count': 3, 
              'missing_estimate_count': 1}],
            [{'avg_cycle_hours': 48.5, 'issue_count': 10}],
            [{'total_blocked_hours': 24.0}],
            [{'reopened_count': 2, 'resolved_count': 20, 'reopen_rate_pct': 10.0}]
        ]
        
        # First call - should hit database
        result1 = dashboard_queries.get_top_row_metrics(project='TEST')
        
        # Reset mock to verify second call doesn't hit database
        mock_db.execute_query.reset_mock()
        
        # Second call - should use cache
        result2 = dashboard_queries.get_top_row_metrics(project='TEST')
        
        assert result1 == result2
        assert mock_db.execute_query.call_count == 0  # No database calls
    
    def test_get_per_assignee_metrics_basic(self, dashboard_queries, mock_db):
        """Test get_per_assignee_metrics with basic data."""
        # Mock database responses
        mock_db.execute_query.side_effect = [
            # Throughput query - returns assignee_id, assignee_name, resolved_count
            [
                {'assignee_id': 'user1', 'assignee_name': 'User One', 'resolved_count': 5},
                {'assignee_id': 'user2', 'assignee_name': 'User Two', 'resolved_count': 3}
            ],
            # Stalled tickets query - needs all fields from the query
            [
                {'issue_id': 'TEST-4', 'summary': 'Stalled', 'status': 'In Progress',
                 'assignee_name': 'User One', 'priority': 'High',
                 'last_update': datetime.now() - timedelta(days=10), 'days_stalled': 10}
            ]
        ]
        
        result = dashboard_queries.get_per_assignee_metrics(project='TEST')
        
        assert len(result) >= 1
        # Results should be sorted by throughput descending
        if len(result) > 1:
            assert result[0]['throughput'] >= result[1]['throughput']
    
    def test_get_risk_metrics_basic(self, dashboard_queries, mock_db):
        """Test get_risk_metrics with basic data."""
        # Mock database responses
        mock_db.execute_query.side_effect = [
            # Blocked issues query
            [
                {'issue_id': 'TEST-1', 'summary': 'Blocked issue', 'status': 'Blocked',
                 'assignee_id': 'user1', 'assignee_name': 'User One', 'priority': 'High',
                 'updated_at': datetime.now() - timedelta(days=5), 'days_blocked': 5}
            ],
            # Longest blocked query
            [
                {'issue_id': 'TEST-1', 'summary': 'Blocked issue', 'status': 'Blocked',
                 'assignee_id': 'user1', 'assignee_name': 'User One', 'priority': 'High',
                 'total_blocked_hours': 120.0, 'total_blocked_days': 5.0}
            ]
        ]
        
        result = dashboard_queries.get_risk_metrics(project='TEST', limit=10)
        
        assert 'blocked_issues_count' in result
        assert 'blocked_issues' in result
        assert 'longest_blocked' in result
        assert result['blocked_issues_count'] == 1
        assert len(result['longest_blocked']) == 1
    
    def test_get_sprint_summary(self, dashboard_queries, mock_db):
        """Test get_sprint_summary."""
        # Mock database responses
        mock_db.execute_query.side_effect = [
            # Sprint details query
            [{
                'sprint_id': 1,
                'name': 'Sprint 1',
                'start_date': datetime(2024, 1, 1),
                'end_date': datetime(2024, 1, 14),
                'state': 'active',
                'goal': 'Complete features'
            }],
            # Status counts query
            [
                {'status': 'To Do', 'count': 5},
                {'status': 'In Progress', 'count': 3},
                {'status': 'Done', 'count': 2}
            ],
            # Additional queries for top_row_metrics
            [{'untriaged_count': 2, 'avg_days_in_backlog': 5.0, 
              'missing_priority_count': 1, 'missing_labels_count': 1, 
              'missing_estimate_count': 0}],
            [{'avg_cycle_hours': 24.0, 'issue_count': 5}],
            [{'total_blocked_hours': 12.0}],
            [{'reopened_count': 0, 'resolved_count': 2, 'reopen_rate_pct': 0.0}],
            # Additional queries for per_assignee_metrics
            [{'assignee_id': 'user1', 'assignee_name': 'User One', 'resolved_count': 3}],
            [{'issue_id': 'TEST-2', 'summary': 'Stalled', 'status': 'In Progress',
              'assignee_name': 'User One', 'priority': 'Medium',
              'last_update': datetime.now() - timedelta(days=8), 'days_stalled': 8}],
            [{'assignee_id': 'user1'}],  # Sprint filter query
            # Additional queries for risk_metrics
            [{'issue_id': 'TEST-3', 'summary': 'Blocked', 'status': 'Blocked',
              'assignee_id': 'user1', 'assignee_name': 'User One', 'priority': 'High',
              'updated_at': datetime.now(), 'days_blocked': 1}],
            [{'issue_id': 'TEST-3', 'summary': 'Blocked', 'status': 'Blocked',
              'assignee_id': 'user1', 'assignee_name': 'User One', 'priority': 'High',
              'total_blocked_hours': 24.0, 'total_blocked_days': 1.0}]
        ]
        
        result = dashboard_queries.get_sprint_summary(sprint_id=1, project='TEST')
        
        assert 'sprint_info' in result
        assert 'status_counts' in result
        assert 'total_issues' in result
        assert 'top_row_metrics' in result
        assert 'per_assignee_metrics' in result
        assert 'risk_metrics' in result
        assert result['sprint_info']['sprint_id'] == 1
        assert result['total_issues'] == 10
    
    def test_filter_by_sprint(self, dashboard_queries, mock_db):
        """Test _filter_by_sprint method."""
        assignee_metrics = {
            'user1': {'assignee_id': 'user1', 'throughput': 5, 'stalled_count': 1},
            'user2': {'assignee_id': 'user2', 'throughput': 3, 'stalled_count': 0},
            'user3': {'assignee_id': 'user3', 'throughput': 2, 'stalled_count': 2}
        }
        
        # Mock query to return only user1 and user2 in sprint
        mock_db.execute_query.return_value = [
            {'assignee_id': 'user1'},
            {'assignee_id': 'user2'}
        ]
        
        result = dashboard_queries._filter_by_sprint(assignee_metrics, sprint_id=1)
        
        assert len(result) == 2
        assert 'user1' in result
        assert 'user2' in result
        assert 'user3' not in result
    
    def test_query_timeout_handling(self, dashboard_queries, mock_db):
        """Test query timeout handling with fallback to cache."""
        # Set very short timeout
        dashboard_queries.query_timeout = 0.001
        
        # Pre-populate cache
        cached_data = {
            'untriaged_count': 5,
            'avg_cycle_time_hours': 24.0,
            'blocked_hours_per_week': 10.0,
            'reopen_rate_pct': 5.0
        }
        cache_key = dashboard_queries._get_cache_key(
            "get_top_row_metrics",
            project=None,
            sprint_id=None,
            assignee_id=None,
            window_days=30
        )
        dashboard_queries._set_cache(cache_key, cached_data)
        
        # Mock slow query
        def slow_query(*args, **kwargs):
            import time
            time.sleep(0.1)
            return []
        
        mock_db.execute_query.side_effect = slow_query
        
        # Should return cached data instead of raising
        result = dashboard_queries.get_top_row_metrics()
        assert result == cached_data
    
    def test_empty_results_handling(self, dashboard_queries, mock_db):
        """Test handling of empty query results."""
        # Mock empty responses
        mock_db.execute_query.return_value = []
        
        # Should handle gracefully with default values
        result = dashboard_queries.get_per_assignee_metrics(project='TEST')
        
        assert isinstance(result, list)
        assert len(result) == 0


class TestDashboardQueriesIntegration:
    """Integration tests for DashboardQueries (require database)."""
    
    @pytest.mark.skip(reason="Requires database connection")
    def test_get_top_row_metrics_integration(self):
        """Integration test for get_top_row_metrics."""
        # This would test against a real database
        pass
    
    @pytest.mark.skip(reason="Requires database connection")
    def test_get_per_assignee_metrics_integration(self):
        """Integration test for get_per_assignee_metrics."""
        # This would test against a real database
        pass
    
    @pytest.mark.skip(reason="Requires database connection")
    def test_get_risk_metrics_integration(self):
        """Integration test for get_risk_metrics."""
        # This would test against a real database
        pass
