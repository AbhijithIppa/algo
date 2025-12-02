"""Unit tests for database connection module."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from src.storage.db import DatabaseConnection


class TestDatabaseConnection:
    """Test DatabaseConnection class."""
    
    def test_initialization_with_defaults(self):
        """Test database connection initialization with default values."""
        with patch.dict('os.environ', {}, clear=True):
            db = DatabaseConnection()
            
            assert db.host == 'localhost'
            assert db.port == 5432
            assert db.database == 'jira_analytics'
            assert db.user == 'analytics_user'
            assert db.password == 'analytics_pass'
            assert db.min_connections == 1
            assert db.max_connections == 10
    
    def test_initialization_with_env_vars(self):
        """Test database connection initialization with environment variables."""
        env_vars = {
            'DB_HOST': 'testhost',
            'DB_PORT': '5433',
            'DB_NAME': 'testdb',
            'DB_USER': 'testuser',
            'DB_PASSWORD': 'testpass',
        }
        
        with patch.dict('os.environ', env_vars):
            db = DatabaseConnection()
            
            assert db.host == 'testhost'
            assert db.port == 5433
            assert db.database == 'testdb'
            assert db.user == 'testuser'
            assert db.password == 'testpass'
    
    def test_initialization_with_explicit_params(self):
        """Test database connection initialization with explicit parameters."""
        db = DatabaseConnection(
            host='customhost',
            port=5434,
            database='customdb',
            user='customuser',
            password='custompass',
            min_connections=2,
            max_connections=20,
        )
        
        assert db.host == 'customhost'
        assert db.port == 5434
        assert db.database == 'customdb'
        assert db.user == 'customuser'
        assert db.password == 'custompass'
        assert db.min_connections == 2
        assert db.max_connections == 20
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_initialize_pool_success(self, mock_pool_class):
        """Test successful connection pool initialization."""
        mock_pool = Mock()
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        assert db._pool == mock_pool
        mock_pool_class.assert_called_once()
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_initialize_pool_already_initialized(self, mock_pool_class):
        """Test that initializing pool twice logs a warning."""
        mock_pool = Mock()
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        db.initialize_pool()  # Second call
        
        # Should only be called once
        assert mock_pool_class.call_count == 1
    
    def test_close_pool(self):
        """Test closing connection pool."""
        db = DatabaseConnection()
        mock_pool = Mock()
        db._pool = mock_pool
        
        db.close_pool()
        
        mock_pool.closeall.assert_called_once()
        assert db._pool is None
    
    def test_get_connection_without_pool(self):
        """Test that get_connection raises error if pool not initialized."""
        db = DatabaseConnection()
        
        with pytest.raises(RuntimeError, match="Connection pool not initialized"):
            with db.get_connection():
                pass
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_get_connection_success(self, mock_pool_class):
        """Test successful connection retrieval from pool."""
        mock_conn = Mock()
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        with db.get_connection() as conn:
            assert conn == mock_conn
        
        mock_pool.getconn.assert_called_once()
        mock_pool.putconn.assert_called_once_with(mock_conn)
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_get_cursor_commit(self, mock_pool_class):
        """Test get_cursor with commit."""
        mock_cursor = Mock()
        mock_conn = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        with db.get_cursor(commit=True) as cur:
            assert cur == mock_cursor
        
        mock_conn.commit.assert_called_once()
        mock_cursor.close.assert_called_once()
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_get_cursor_rollback_on_error(self, mock_pool_class):
        """Test get_cursor rolls back on error."""
        mock_cursor = Mock()
        mock_conn = Mock()
        mock_conn.cursor.return_value = mock_cursor
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        with pytest.raises(ValueError):
            with db.get_cursor(commit=True):
                raise ValueError("Test error")
        
        mock_conn.rollback.assert_called_once()
        mock_cursor.close.assert_called_once()
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_execute_query(self, mock_pool_class):
        """Test execute_query method."""
        mock_cursor = MagicMock()
        mock_cursor.fetchall.return_value = [{'id': 1, 'name': 'test'}]
        mock_conn = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        result = db.execute_query("SELECT * FROM test", (1,))
        
        assert result == [{'id': 1, 'name': 'test'}]
        mock_cursor.execute.assert_called_once_with("SELECT * FROM test", (1,))
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_execute_update(self, mock_pool_class):
        """Test execute_update method."""
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 5
        mock_conn = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        rowcount = db.execute_update("UPDATE test SET name = %s", ('newname',))
        
        assert rowcount == 5
        mock_cursor.execute.assert_called_once()
        mock_conn.commit.assert_called_once()
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_health_check_success(self, mock_pool_class):
        """Test successful health check."""
        mock_cursor = MagicMock()
        mock_cursor.fetchone.return_value = (1,)
        mock_conn = MagicMock()
        mock_conn.cursor.return_value = mock_cursor
        mock_pool = Mock()
        mock_pool.getconn.return_value = mock_conn
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        assert db.health_check() is True
        mock_cursor.execute.assert_called_once_with("SELECT 1")
    
    @patch('src.storage.db.psycopg2.pool.SimpleConnectionPool')
    def test_health_check_failure(self, mock_pool_class):
        """Test health check failure."""
        mock_pool = Mock()
        mock_pool.getconn.side_effect = Exception("Connection failed")
        mock_pool_class.return_value = mock_pool
        
        db = DatabaseConnection()
        db.initialize_pool()
        
        assert db.health_check() is False
