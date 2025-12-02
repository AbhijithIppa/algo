"""Database connection module with psycopg2 connection pooling."""

import os
import logging
from contextlib import contextmanager
from typing import Optional, Generator
import psycopg2
from psycopg2 import pool, extras
from psycopg2.extensions import connection, cursor

logger = logging.getLogger(__name__)


class DatabaseConnection:
    """Manages PostgreSQL connection pool for the analytics store."""
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        min_connections: int = 1,
        max_connections: int = 10,
    ):
        """Initialize database connection pool.
        
        Args:
            host: Database host (defaults to env var DB_HOST or 'localhost')
            port: Database port (defaults to env var DB_PORT or 5432)
            database: Database name (defaults to env var DB_NAME or 'jira_analytics')
            user: Database user (defaults to env var DB_USER or 'analytics_user')
            password: Database password (defaults to env var DB_PASSWORD)
            min_connections: Minimum number of connections in pool
            max_connections: Maximum number of connections in pool
        """
        self.host = host or os.getenv('DB_HOST', 'localhost')
        self.port = port or int(os.getenv('DB_PORT', '5432'))
        self.database = database or os.getenv('DB_NAME', 'jira_analytics')
        self.user = user or os.getenv('DB_USER', 'analytics_user')
        self.password = password or os.getenv('DB_PASSWORD', 'analytics_pass')
        
        self.min_connections = min_connections
        self.max_connections = max_connections
        self._pool: Optional[pool.SimpleConnectionPool] = None
        
    def initialize_pool(self) -> None:
        """Initialize the connection pool."""
        if self._pool is not None:
            logger.warning("Connection pool already initialized")
            return
            
        try:
            self._pool = psycopg2.pool.SimpleConnectionPool(
                self.min_connections,
                self.max_connections,
                host=self.host,
                port=self.port,
                database=self.database,
                user=self.user,
                password=self.password,
                cursor_factory=extras.RealDictCursor,
            )
            logger.info(
                f"Database connection pool initialized: "
                f"{self.min_connections}-{self.max_connections} connections"
            )
        except psycopg2.Error as e:
            logger.error(f"Failed to initialize connection pool: {e}")
            raise
    
    def close_pool(self) -> None:
        """Close all connections in the pool."""
        if self._pool is not None:
            self._pool.closeall()
            self._pool = None
            logger.info("Database connection pool closed")
    
    @contextmanager
    def get_connection(self) -> Generator[connection, None, None]:
        """Get a connection from the pool.
        
        Yields:
            A database connection from the pool
            
        Raises:
            RuntimeError: If pool is not initialized
        """
        if self._pool is None:
            raise RuntimeError("Connection pool not initialized. Call initialize_pool() first.")
        
        conn = None
        try:
            conn = self._pool.getconn()
            yield conn
        except psycopg2.Error as e:
            logger.error(f"Database error: {e}")
            if conn:
                conn.rollback()
            raise
        finally:
            if conn:
                self._pool.putconn(conn)
    
    @contextmanager
    def get_cursor(self, commit: bool = True) -> Generator[cursor, None, None]:
        """Get a cursor with automatic transaction management.
        
        Args:
            commit: Whether to commit the transaction on success
            
        Yields:
            A database cursor
        """
        with self.get_connection() as conn:
            cur = conn.cursor()
            try:
                yield cur
                if commit:
                    conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"Transaction rolled back due to error: {e}")
                raise
            finally:
                cur.close()
    
    def execute_query(self, query: str, params: Optional[tuple] = None) -> list:
        """Execute a SELECT query and return results.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            List of result rows as dictionaries
        """
        with self.get_cursor(commit=False) as cur:
            cur.execute(query, params)
            return cur.fetchall()
    
    def execute_update(self, query: str, params: Optional[tuple] = None) -> int:
        """Execute an INSERT/UPDATE/DELETE query.
        
        Args:
            query: SQL query string
            params: Query parameters
            
        Returns:
            Number of affected rows
        """
        with self.get_cursor(commit=True) as cur:
            cur.execute(query, params)
            return cur.rowcount
    
    def execute_batch(self, query: str, params_list: list) -> None:
        """Execute a batch of queries efficiently.
        
        Args:
            query: SQL query string with placeholders
            params_list: List of parameter tuples
        """
        with self.get_cursor(commit=True) as cur:
            extras.execute_batch(cur, query, params_list)
    
    def health_check(self) -> bool:
        """Check if database connection is healthy.
        
        Returns:
            True if connection is healthy, False otherwise
        """
        try:
            with self.get_cursor(commit=False) as cur:
                cur.execute("SELECT 1")
                result = cur.fetchone()
                return result is not None
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False


# Global database connection instance
_db_connection: Optional[DatabaseConnection] = None


def get_db() -> DatabaseConnection:
    """Get the global database connection instance.
    
    Returns:
        The global DatabaseConnection instance
    """
    global _db_connection
    if _db_connection is None:
        _db_connection = DatabaseConnection()
        _db_connection.initialize_pool()
    return _db_connection


def close_db() -> None:
    """Close the global database connection."""
    global _db_connection
    if _db_connection is not None:
        _db_connection.close_pool()
        _db_connection = None
