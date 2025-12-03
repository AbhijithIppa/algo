"""Tests for AnalyticsStore class."""

import pytest
from unittest.mock import Mock, MagicMock, patch, call
from datetime import datetime
import json

from src.storage.analytics_store import AnalyticsStore
from src.normalizer.models import (
    NormalizedIssue,
    User,
    ChangelogEntry,
    Comment,
    SprintEntry,
)


@pytest.fixture
def mock_db():
    """Create a mock DatabaseConnection."""
    db = Mock()
    db.execute_update = Mock(return_value=1)
    db.execute_batch = Mock()
    db.execute_query = Mock(return_value=[])
    
    # Mock connection context manager
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__ = Mock(return_value=mock_cursor)
    mock_conn.cursor.return_value.__exit__ = Mock(return_value=False)
    
    db.get_connection.return_value.__enter__ = Mock(return_value=mock_conn)
    db.get_connection.return_value.__exit__ = Mock(return_value=False)
    
    return db


@pytest.fixture
def analytics_store(mock_db):
    """Create an AnalyticsStore with mocked database."""
    return AnalyticsStore(db=mock_db)


@pytest.fixture
def sample_issue():
    """Create a sample NormalizedIssue for testing."""
    return NormalizedIssue(
        issue_id="PROJ-123",
        project="PROJ",
        type="Story",
        summary="Test issue",
        description="Test description",
        status="In Progress",
        created_at=datetime(2024, 1, 1, 10, 0, 0),
        updated_at=datetime(2024, 1, 2, 10, 0, 0),
        reporter=User(id="user1", display_name="User One", email="user1@example.com"),
        assignee=User(id="user2", display_name="User Two", email="user2@example.com"),
        labels=["backend", "api"],
        components=["auth", "database"],
        priority="High",
        resolution=None,
        changelog=[
            ChangelogEntry(
                at=datetime(2024, 1, 1, 11, 0, 0),
                field="status",
                from_val="To Do",
                to_val="In Progress",
                by="user2"
            )
        ],
        comments=[
            Comment(
                id="comment1",
                author="user1",
                created=datetime(2024, 1, 1, 12, 0, 0),
                body="This is a test comment"
            )
        ],
        sprint_history=[
            SprintEntry(
                sprint_id=1,
                entered_at=datetime(2024, 1, 1, 9, 0, 0),
                left_at=None
            )
        ],
        fix_versions=[],
        issue_links=[],
        raw_json={"key": "PROJ-123", "fields": {}}
    )


@pytest.mark.unit
class TestAnalyticsStore:
    """Test suite for AnalyticsStore class."""
    
    def test_initialization(self, mock_db):
        """Test AnalyticsStore initialization."""
        store = AnalyticsStore(db=mock_db)
        assert store.db == mock_db
    
    def test_initialization_with_default_db(self):
        """Test AnalyticsStore initialization with default db."""
        with patch('src.storage.analytics_store.get_db') as mock_get_db:
            mock_get_db.return_value = Mock()
            store = AnalyticsStore()
            assert store.db is not None
            mock_get_db.assert_called_once()
    
    def test_upsert_issue(self, analytics_store, mock_db, sample_issue):
        """Test upserting an issue."""
        analytics_store.upsert_issue(sample_issue)
        
        # Verify execute_update was called
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        
        # Verify SQL contains INSERT and ON CONFLICT
        sql = call_args[0][0]
        assert "INSERT INTO issues" in sql
        assert "ON CONFLICT (issue_id) DO UPDATE" in sql
        
        # Verify parameters
        params = call_args[0][1]
        assert params[0] == "PROJ-123"  # issue_id
        assert params[1] == "PROJ"  # project
        assert params[2] == "Story"  # type
    
    def test_insert_changelogs(self, analytics_store, mock_db, sample_issue):
        """Test inserting changelogs."""
        analytics_store.insert_changelogs(sample_issue.changelog, sample_issue.issue_id)
        
        # Verify execute_batch was called
        assert mock_db.execute_batch.called
        call_args = mock_db.execute_batch.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert "INSERT INTO changelogs" in sql
        assert "ON CONFLICT" in sql
        
        # Verify parameters
        params_list = call_args[0][1]
        assert len(params_list) == 1
        assert params_list[0][0] == "PROJ-123"  # issue_id
        assert params_list[0][2] == "status"  # field
    
    def test_insert_changelogs_empty_list(self, analytics_store, mock_db):
        """Test inserting empty changelog list."""
        analytics_store.insert_changelogs([], "PROJ-123")
        
        # Verify execute_batch was NOT called
        assert not mock_db.execute_batch.called
    
    def test_insert_comments(self, analytics_store, mock_db, sample_issue):
        """Test inserting comments."""
        analytics_store.insert_comments(sample_issue.comments, sample_issue.issue_id)
        
        # Verify execute_batch was called
        assert mock_db.execute_batch.called
        call_args = mock_db.execute_batch.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert "INSERT INTO comments" in sql
        assert "ON CONFLICT (id) DO UPDATE" in sql
        
        # Verify parameters
        params_list = call_args[0][1]
        assert len(params_list) == 1
        assert params_list[0][0] == "comment1"  # comment id
        assert params_list[0][1] == "PROJ-123"  # issue_id
    
    def test_insert_comments_empty_list(self, analytics_store, mock_db):
        """Test inserting empty comments list."""
        analytics_store.insert_comments([], "PROJ-123")
        
        # Verify execute_batch was NOT called
        assert not mock_db.execute_batch.called
    
    def test_upsert_sprint(self, analytics_store, mock_db):
        """Test upserting a sprint."""
        analytics_store.upsert_sprint(
            sprint_id=1,
            name="Sprint 1",
            start_date=datetime(2024, 1, 1),
            end_date=datetime(2024, 1, 14),
            state="active",
            goal="Complete feature X"
        )
        
        # Verify execute_update was called
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert "INSERT INTO sprints" in sql
        assert "ON CONFLICT (sprint_id) DO UPDATE" in sql
        
        # Verify parameters
        params = call_args[0][1]
        assert params[0] == 1  # sprint_id
        assert params[1] == "Sprint 1"  # name
    
    def test_insert_sprint_history(self, analytics_store, mock_db, sample_issue):
        """Test inserting sprint history."""
        analytics_store.insert_sprint_history(sample_issue.sprint_history, sample_issue.issue_id)
        
        # Verify execute_batch was called
        assert mock_db.execute_batch.called
        call_args = mock_db.execute_batch.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert "INSERT INTO issue_sprint_history" in sql
        assert "ON CONFLICT" in sql
        
        # Verify parameters
        params_list = call_args[0][1]
        assert len(params_list) == 1
        assert params_list[0][0] == "PROJ-123"  # issue_id
        assert params_list[0][1] == 1  # sprint_id
    
    def test_insert_sprint_history_empty_list(self, analytics_store, mock_db):
        """Test inserting empty sprint history list."""
        analytics_store.insert_sprint_history([], "PROJ-123")
        
        # Verify execute_batch was NOT called
        assert not mock_db.execute_batch.called
    
    def test_insert_signals(self, analytics_store, mock_db):
        """Test inserting signals."""
        signals = [
            {
                'issue_id': 'PROJ-123',
                'signal_name': 'cycle_time',
                'value': 24.5,
                'metadata': {'unit': 'hours'},
                'window_start': datetime(2024, 1, 1),
                'window_end': datetime(2024, 1, 31)
            },
            {
                'signal_name': 'reopen_rate',
                'value': 5.2,
                'metadata': {'unit': 'percentage'}
            }
        ]
        
        analytics_store.insert_signals(signals)
        
        # Verify execute_batch was called
        assert mock_db.execute_batch.called
        call_args = mock_db.execute_batch.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert "INSERT INTO signals" in sql
        
        # Verify parameters
        params_list = call_args[0][1]
        assert len(params_list) == 2
        assert params_list[0][1] == 'cycle_time'  # signal_name
        assert params_list[1][1] == 'reopen_rate'  # signal_name
    
    def test_insert_signals_empty_list(self, analytics_store, mock_db):
        """Test inserting empty signals list."""
        analytics_store.insert_signals([])
        
        # Verify execute_batch was NOT called
        assert not mock_db.execute_batch.called
    
    def test_store_normalized_issue(self, analytics_store, mock_db, sample_issue):
        """Test storing a complete normalized issue."""
        with patch.object(analytics_store, 'upsert_issue') as mock_upsert:
            with patch.object(analytics_store, 'insert_changelogs') as mock_changelogs:
                with patch.object(analytics_store, 'insert_comments') as mock_comments:
                    with patch.object(analytics_store, 'upsert_sprint') as mock_sprint:
                        with patch.object(analytics_store, 'insert_sprint_history') as mock_sprint_history:
                            analytics_store.store_normalized_issue(sample_issue)
                            
                            # Verify all methods were called
                            mock_upsert.assert_called_once()
                            mock_changelogs.assert_called_once()
                            mock_comments.assert_called_once()
                            mock_sprint.assert_called_once()
                            mock_sprint_history.assert_called_once()
    
    def test_get_issue(self, analytics_store, mock_db):
        """Test retrieving an issue."""
        mock_db.execute_query.return_value = [{'issue_id': 'PROJ-123', 'project': 'PROJ'}]
        
        result = analytics_store.get_issue('PROJ-123')
        
        assert result is not None
        assert result['issue_id'] == 'PROJ-123'
        assert mock_db.execute_query.called
    
    def test_get_issue_not_found(self, analytics_store, mock_db):
        """Test retrieving a non-existent issue."""
        mock_db.execute_query.return_value = []
        
        result = analytics_store.get_issue('PROJ-999')
        
        assert result is None
    
    def test_count_issues(self, analytics_store, mock_db):
        """Test counting all issues."""
        mock_db.execute_query.return_value = [{'count': 42}]
        
        count = analytics_store.count_issues()
        
        assert count == 42
        assert mock_db.execute_query.called
    
    def test_count_issues_by_id(self, analytics_store, mock_db):
        """Test counting issues by ID."""
        mock_db.execute_query.return_value = [{'count': 1}]
        
        count = analytics_store.count_issues(issue_id='PROJ-123')
        
        assert count == 1
        call_args = mock_db.execute_query.call_args
        assert 'WHERE issue_id' in call_args[0][0]
    
    def test_transaction_context_manager_success(self, analytics_store, mock_db):
        """Test transaction context manager commits on success."""
        mock_conn = MagicMock()
        mock_db.get_connection.return_value.__enter__ = Mock(return_value=mock_conn)
        mock_db.get_connection.return_value.__exit__ = Mock(return_value=False)
        
        with analytics_store.transaction() as conn:
            assert conn == mock_conn
        
        mock_conn.commit.assert_called_once()
        mock_conn.rollback.assert_not_called()
    
    def test_transaction_context_manager_rollback_on_error(self, analytics_store, mock_db):
        """Test transaction context manager rolls back on error."""
        mock_conn = MagicMock()
        mock_db.get_connection.return_value.__enter__ = Mock(return_value=mock_conn)
        mock_db.get_connection.return_value.__exit__ = Mock(return_value=False)
        
        with pytest.raises(ValueError):
            with analytics_store.transaction() as conn:
                raise ValueError("Test error")
        
        mock_conn.rollback.assert_called_once()
        mock_conn.commit.assert_not_called()
    
    def test_upsert_issue_with_connection(self, analytics_store, sample_issue):
        """Test upserting an issue with provided connection."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__ = Mock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = Mock(return_value=False)
        
        analytics_store.upsert_issue(sample_issue, conn=mock_conn)
        
        # Verify cursor was used
        mock_conn.cursor.assert_called_once()
        mock_cursor.execute.assert_called_once()
    
    def test_get_checkpoint(self, analytics_store, mock_db):
        """Test getting checkpoint timestamp for a project."""
        checkpoint_time = datetime(2024, 1, 15, 10, 0, 0)
        mock_db.execute_query.return_value = [{'last_updated_at': checkpoint_time}]
        
        result = analytics_store.get_checkpoint('PROJ')
        
        assert result == checkpoint_time
        assert mock_db.execute_query.called
        call_args = mock_db.execute_query.call_args
        assert 'SELECT last_updated_at' in call_args[0][0]
        assert 'FROM sync_checkpoints' in call_args[0][0]
        assert call_args[0][1] == ('PROJ',)
    
    def test_get_checkpoint_not_found(self, analytics_store, mock_db):
        """Test getting checkpoint for project with no checkpoint."""
        mock_db.execute_query.return_value = []
        
        result = analytics_store.get_checkpoint('PROJ')
        
        assert result is None
    
    def test_set_checkpoint(self, analytics_store, mock_db):
        """Test setting checkpoint timestamp for a project."""
        checkpoint_time = datetime(2024, 1, 15, 10, 0, 0)
        
        analytics_store.set_checkpoint('PROJ', checkpoint_time, sync_type='backfill')
        
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert 'INSERT INTO sync_checkpoints' in sql
        assert 'ON CONFLICT (project) DO UPDATE' in sql
        
        # Verify parameters
        params = call_args[0][1]
        assert params[0] == 'PROJ'
        assert params[1] == checkpoint_time
        assert params[2] == 'backfill'
    
    def test_set_checkpoint_with_metadata(self, analytics_store, mock_db):
        """Test setting checkpoint with metadata."""
        checkpoint_time = datetime(2024, 1, 15, 10, 0, 0)
        metadata = {'issues_processed': 100, 'pages': 5}
        
        analytics_store.set_checkpoint('PROJ', checkpoint_time, metadata=metadata)
        
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        params = call_args[0][1]
        
        # Verify metadata is JSON serialized
        assert params[3] == json.dumps(metadata)
    
    def test_initialize_checkpoint(self, analytics_store, mock_db):
        """Test initializing checkpoint for a new project."""
        initial_time = datetime(2024, 1, 1, 0, 0, 0)
        mock_db.execute_update.return_value = 1  # 1 row inserted
        
        analytics_store.initialize_checkpoint('PROJ', initial_time)
        
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        
        # Verify SQL
        sql = call_args[0][0]
        assert 'INSERT INTO sync_checkpoints' in sql
        assert 'ON CONFLICT (project) DO NOTHING' in sql
        
        # Verify parameters
        params = call_args[0][1]
        assert params[0] == 'PROJ'
        assert params[1] == initial_time
        assert params[2] == 'backfill'
    
    def test_initialize_checkpoint_default_timestamp(self, analytics_store, mock_db):
        """Test initializing checkpoint with default epoch timestamp."""
        mock_db.execute_update.return_value = 1
        
        analytics_store.initialize_checkpoint('PROJ')
        
        assert mock_db.execute_update.called
        call_args = mock_db.execute_update.call_args
        params = call_args[0][1]
        
        # Verify default epoch timestamp
        assert params[1] == datetime(1970, 1, 1)
    
    def test_initialize_checkpoint_already_exists(self, analytics_store, mock_db):
        """Test initializing checkpoint when one already exists."""
        mock_db.execute_update.return_value = 0  # 0 rows inserted (conflict)
        
        analytics_store.initialize_checkpoint('PROJ')
        
        # Should still call execute_update, but no error
        assert mock_db.execute_update.called
    
    def test_get_all_checkpoints(self, analytics_store, mock_db):
        """Test getting all project checkpoints."""
        checkpoints = [
            {
                'project': 'PROJ1',
                'last_updated_at': datetime(2024, 1, 15, 10, 0, 0),
                'last_sync_at': datetime(2024, 1, 15, 10, 5, 0),
                'sync_type': 'backfill',
                'metadata': None
            },
            {
                'project': 'PROJ2',
                'last_updated_at': datetime(2024, 1, 16, 10, 0, 0),
                'last_sync_at': datetime(2024, 1, 16, 10, 5, 0),
                'sync_type': 'delta_poll',
                'metadata': '{"issues": 50}'
            }
        ]
        mock_db.execute_query.return_value = checkpoints
        
        result = analytics_store.get_all_checkpoints()
        
        assert len(result) == 2
        assert result[0]['project'] == 'PROJ1'
        assert result[1]['project'] == 'PROJ2'
        assert mock_db.execute_query.called
    
    def test_get_checkpoint_with_connection(self, analytics_store):
        """Test getting checkpoint with provided connection."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        checkpoint_time = datetime(2024, 1, 15, 10, 0, 0)
        mock_cursor.fetchone.return_value = {'last_updated_at': checkpoint_time}
        mock_conn.cursor.return_value.__enter__ = Mock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = Mock(return_value=False)
        
        result = analytics_store.get_checkpoint('PROJ', conn=mock_conn)
        
        assert result == checkpoint_time
        mock_conn.cursor.assert_called_once()
        mock_cursor.execute.assert_called_once()
    
    def test_set_checkpoint_with_connection(self, analytics_store):
        """Test setting checkpoint with provided connection."""
        mock_conn = MagicMock()
        mock_cursor = MagicMock()
        mock_conn.cursor.return_value.__enter__ = Mock(return_value=mock_cursor)
        mock_conn.cursor.return_value.__exit__ = Mock(return_value=False)
        
        checkpoint_time = datetime(2024, 1, 15, 10, 0, 0)
        analytics_store.set_checkpoint('PROJ', checkpoint_time, conn=mock_conn)
        
        mock_conn.cursor.assert_called_once()
        mock_cursor.execute.assert_called_once()
