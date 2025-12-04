"""
Analytics Store for JIRA data.

This module provides the AnalyticsStore class for persisting normalized JIRA data
to PostgreSQL with support for idempotent upserts, batch operations, and transactions.
"""

import logging
import json
from typing import List, Optional, Dict, Any
from contextlib import contextmanager
from datetime import datetime
import psycopg2
from psycopg2 import extras
from psycopg2.extensions import connection

from src.storage.db import DatabaseConnection, get_db
from src.normalizer.models import (
    NormalizedIssue,
    ChangelogEntry,
    Comment,
    SprintEntry,
)

logger = logging.getLogger(__name__)


class AnalyticsStore:
    """
    Analytics Store for persisting normalized JIRA data.
    
    Provides methods for upserting issues, inserting changelogs, comments,
    sprints, sprint history, and signals with support for batch operations
    and transaction management.
    """
    
    def __init__(self, db: Optional[DatabaseConnection] = None):
        """
        Initialize the AnalyticsStore.
        
        Args:
            db: DatabaseConnection instance (uses global instance if None)
        """
        self.db = db or get_db()
    
    @contextmanager
    def transaction(self):
        """
        Context manager for transaction support.
        
        Yields:
            A database connection with transaction management
            
        Example:
            with store.transaction() as conn:
                store.upsert_issue(issue, conn=conn)
                store.insert_changelogs(issue.changelog, issue.issue_id, conn=conn)
        """
        with self.db.get_connection() as conn:
            try:
                yield conn
                conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"Transaction rolled back: {e}")
                raise
    
    def upsert_issue(
        self,
        issue: NormalizedIssue,
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert or update an issue in the analytics store.
        
        Uses ON CONFLICT DO UPDATE to ensure idempotent ingestion.
        
        Args:
            issue: NormalizedIssue to upsert
            conn: Optional database connection (creates new if None)
        """
        query = """
            INSERT INTO issues (
                issue_id, project, type, summary, description, status,
                created_at, updated_at, reporter_id, reporter_name,
                assignee_id, assignee_name, priority, resolution,
                labels, components, raw_json
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (issue_id) DO UPDATE SET
                project = EXCLUDED.project,
                type = EXCLUDED.type,
                summary = EXCLUDED.summary,
                description = EXCLUDED.description,
                status = EXCLUDED.status,
                created_at = EXCLUDED.created_at,
                updated_at = EXCLUDED.updated_at,
                reporter_id = EXCLUDED.reporter_id,
                reporter_name = EXCLUDED.reporter_name,
                assignee_id = EXCLUDED.assignee_id,
                assignee_name = EXCLUDED.assignee_name,
                priority = EXCLUDED.priority,
                resolution = EXCLUDED.resolution,
                labels = EXCLUDED.labels,
                components = EXCLUDED.components,
                raw_json = EXCLUDED.raw_json
        """
        
        params = (
            issue.issue_id,
            issue.project,
            issue.type,
            issue.summary,
            issue.description,
            issue.status,
            issue.created_at,
            issue.updated_at,
            issue.reporter.id,
            issue.reporter.display_name,
            issue.assignee.id if issue.assignee else None,
            issue.assignee.display_name if issue.assignee else None,
            issue.priority,
            issue.resolution,
            issue.labels,
            issue.components,
            json.dumps(issue.raw_json) if issue.raw_json else None,
        )
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
        else:
            self.db.execute_update(query, params)
        
        logger.debug(f"Upserted issue: {issue.issue_id}")
    
    def insert_changelogs(
        self,
        changelogs: List[ChangelogEntry],
        issue_id: str,
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert changelog entries with batch insert and unique constraint handling.
        
        Uses ON CONFLICT DO NOTHING to handle duplicate entries gracefully.
        
        Args:
            changelogs: List of ChangelogEntry objects
            issue_id: Issue ID these changelogs belong to
            conn: Optional database connection (creates new if None)
        """
        if not changelogs:
            logger.debug(f"No changelogs to insert for issue {issue_id}")
            return
        
        query = """
            INSERT INTO changelogs (
                issue_id, at, field, from_val, to_val, by_user_id, by_user_name
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (issue_id, at, field, COALESCE(from_val, ''), COALESCE(to_val, '')) DO NOTHING
        """
        
        params_list = [
            (
                issue_id,
                entry.at,
                entry.field,
                entry.from_val,
                entry.to_val,
                entry.by,
                None,  # by_user_name - we only have ID in the model
            )
            for entry in changelogs
        ]
        
        if conn:
            with conn.cursor() as cur:
                extras.execute_batch(cur, query, params_list)
        else:
            self.db.execute_batch(query, params_list)
        
        logger.debug(f"Inserted {len(changelogs)} changelog entries for issue {issue_id}")
    
    def insert_comments(
        self,
        comments: List[Comment],
        issue_id: str,
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert comments with batch insert.
        
        Uses ON CONFLICT DO UPDATE to handle duplicate comment IDs.
        
        Args:
            comments: List of Comment objects
            issue_id: Issue ID these comments belong to
            conn: Optional database connection (creates new if None)
        """
        if not comments:
            logger.debug(f"No comments to insert for issue {issue_id}")
            return
        
        query = """
            INSERT INTO comments (
                id, issue_id, author_id, author_name, created_at, body
            ) VALUES (
                %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (id) DO UPDATE SET
                issue_id = EXCLUDED.issue_id,
                author_id = EXCLUDED.author_id,
                author_name = EXCLUDED.author_name,
                created_at = EXCLUDED.created_at,
                body = EXCLUDED.body
        """
        
        params_list = [
            (
                comment.id,
                issue_id,
                comment.author,
                None,  # author_name - we only have ID in the model
                comment.created,
                comment.body,
            )
            for comment in comments
        ]
        
        if conn:
            with conn.cursor() as cur:
                extras.execute_batch(cur, query, params_list)
        else:
            self.db.execute_batch(query, params_list)
        
        logger.debug(f"Inserted {len(comments)} comments for issue {issue_id}")
    
    def upsert_sprint(
        self,
        sprint_id: int,
        name: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        state: Optional[str] = None,
        goal: Optional[str] = None,
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert or update a sprint in the analytics store.
        
        Uses ON CONFLICT DO UPDATE to ensure idempotent ingestion.
        
        Args:
            sprint_id: Sprint ID
            name: Sprint name
            start_date: Sprint start date
            end_date: Sprint end date
            state: Sprint state (active, closed, future)
            goal: Sprint goal description
            conn: Optional database connection (creates new if None)
        """
        query = """
            INSERT INTO sprints (
                sprint_id, name, start_date, end_date, state, goal
            ) VALUES (
                %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (sprint_id) DO UPDATE SET
                name = COALESCE(EXCLUDED.name, sprints.name),
                start_date = COALESCE(EXCLUDED.start_date, sprints.start_date),
                end_date = COALESCE(EXCLUDED.end_date, sprints.end_date),
                state = COALESCE(EXCLUDED.state, sprints.state),
                goal = COALESCE(EXCLUDED.goal, sprints.goal)
        """
        
        params = (sprint_id, name, start_date, end_date, state, goal)
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
        else:
            self.db.execute_update(query, params)
        
        logger.debug(f"Upserted sprint: {sprint_id}")
    
    def insert_sprint_history(
        self,
        sprint_history: List[SprintEntry],
        issue_id: str,
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert issue-sprint relationship history.
        
        Uses ON CONFLICT DO NOTHING to handle duplicate entries.
        
        Args:
            sprint_history: List of SprintEntry objects
            issue_id: Issue ID
            conn: Optional database connection (creates new if None)
        """
        if not sprint_history:
            logger.debug(f"No sprint history to insert for issue {issue_id}")
            return
        
        query = """
            INSERT INTO issue_sprint_history (
                issue_id, sprint_id, entered_at, left_at
            ) VALUES (
                %s, %s, %s, %s
            )
            ON CONFLICT ON CONSTRAINT idx_issue_sprint_history_unique DO NOTHING
        """
        
        params_list = [
            (
                issue_id,
                entry.sprint_id,
                entry.entered_at,
                entry.left_at,
            )
            for entry in sprint_history
        ]
        
        if conn:
            with conn.cursor() as cur:
                extras.execute_batch(cur, query, params_list)
        else:
            self.db.execute_batch(query, params_list)
        
        logger.debug(f"Inserted {len(sprint_history)} sprint history entries for issue {issue_id}")
    
    def insert_signals(
        self,
        signals: List[Dict[str, Any]],
        conn: Optional[connection] = None
    ) -> None:
        """
        Insert computed signals/metrics.
        
        Args:
            signals: List of signal dictionaries with keys:
                - issue_id (optional): Issue ID (None for aggregate signals)
                - signal_name: Name of the signal
                - value: Numeric value
                - metadata (optional): Additional metadata as dict
                - window_start (optional): Start of time window
                - window_end (optional): End of time window
            conn: Optional database connection (creates new if None)
        """
        if not signals:
            logger.debug("No signals to insert")
            return
        
        query = """
            INSERT INTO signals (
                issue_id, signal_name, value, metadata, window_start, window_end
            ) VALUES (
                %s, %s, %s, %s, %s, %s
            )
        """
        
        params_list = [
            (
                signal.get('issue_id'),
                signal['signal_name'],
                signal['value'],
                json.dumps(signal.get('metadata')) if signal.get('metadata') else None,
                signal.get('window_start'),
                signal.get('window_end'),
            )
            for signal in signals
        ]
        
        if conn:
            with conn.cursor() as cur:
                extras.execute_batch(cur, query, params_list)
        else:
            self.db.execute_batch(query, params_list)
        
        logger.debug(f"Inserted {len(signals)} signals")
    
    def store_normalized_issue(
        self,
        issue: NormalizedIssue,
        conn: Optional[connection] = None
    ) -> None:
        """
        Store a complete normalized issue with all related data.
        
        This is a convenience method that stores the issue, changelogs,
        comments, and sprint history in a single operation.
        
        Args:
            issue: NormalizedIssue to store
            conn: Optional database connection (creates new transaction if None)
        """
        if conn:
            # Use provided connection
            self.upsert_issue(issue, conn=conn)
            self.insert_changelogs(issue.changelog, issue.issue_id, conn=conn)
            self.insert_comments(issue.comments, issue.issue_id, conn=conn)
            
            # Upsert sprints and insert sprint history
            for sprint_entry in issue.sprint_history:
                self.upsert_sprint(sprint_entry.sprint_id, conn=conn)
            self.insert_sprint_history(issue.sprint_history, issue.issue_id, conn=conn)
        else:
            # Create a transaction
            with self.transaction() as trans_conn:
                self.upsert_issue(issue, conn=trans_conn)
                self.insert_changelogs(issue.changelog, issue.issue_id, conn=trans_conn)
                self.insert_comments(issue.comments, issue.issue_id, conn=trans_conn)
                
                # Upsert sprints and insert sprint history
                for sprint_entry in issue.sprint_history:
                    self.upsert_sprint(sprint_entry.sprint_id, conn=trans_conn)
                self.insert_sprint_history(issue.sprint_history, issue.issue_id, conn=trans_conn)
        
        logger.info(f"Stored normalized issue: {issue.issue_id}")
    
    def get_issue(self, issue_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve an issue by ID.
        
        Args:
            issue_id: Issue ID to retrieve
            
        Returns:
            Issue data as dictionary or None if not found
        """
        query = "SELECT * FROM issues WHERE issue_id = %s"
        results = self.db.execute_query(query, (issue_id,))
        return results[0] if results else None
    
    def count_issues(self, issue_id: Optional[str] = None) -> int:
        """
        Count issues, optionally filtered by issue_id.
        
        Args:
            issue_id: Optional issue ID to count
            
        Returns:
            Number of matching issues
        """
        if issue_id:
            query = "SELECT COUNT(*) as count FROM issues WHERE issue_id = %s"
            params = (issue_id,)
        else:
            query = "SELECT COUNT(*) as count FROM issues"
            params = None
        
        results = self.db.execute_query(query, params)
        return results[0]['count'] if results else 0
    
    def get_checkpoint(
        self,
        project: str,
        conn: Optional[connection] = None
    ) -> Optional[datetime]:
        """
        Get the checkpoint timestamp for a project.
        
        Args:
            project: Project key
            conn: Optional database connection (creates new if None)
            
        Returns:
            Checkpoint timestamp or None if no checkpoint exists
        """
        query = """
            SELECT last_updated_at 
            FROM sync_checkpoints 
            WHERE project = %s
        """
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query, (project,))
                result = cur.fetchone()
                return result['last_updated_at'] if result else None
        else:
            results = self.db.execute_query(query, (project,))
            return results[0]['last_updated_at'] if results else None
    
    def set_checkpoint(
        self,
        project: str,
        timestamp: datetime,
        sync_type: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        conn: Optional[connection] = None
    ) -> None:
        """
        Set the checkpoint timestamp for a project.
        
        Uses ON CONFLICT DO UPDATE to handle both insert and update cases.
        
        Args:
            project: Project key
            timestamp: Checkpoint timestamp (most recent issue update time)
            sync_type: Type of sync operation (backfill, webhook, delta_poll)
            metadata: Additional metadata as dictionary
            conn: Optional database connection (creates new if None)
        """
        query = """
            INSERT INTO sync_checkpoints (
                project, last_updated_at, last_sync_at, sync_type, metadata
            ) VALUES (
                %s, %s, NOW(), %s, %s
            )
            ON CONFLICT (project) DO UPDATE SET
                last_updated_at = EXCLUDED.last_updated_at,
                last_sync_at = NOW(),
                sync_type = COALESCE(EXCLUDED.sync_type, sync_checkpoints.sync_type),
                metadata = COALESCE(EXCLUDED.metadata, sync_checkpoints.metadata)
        """
        
        params = (
            project,
            timestamp,
            sync_type,
            json.dumps(metadata) if metadata else None,
        )
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
        else:
            self.db.execute_update(query, params)
        
        logger.info(f"Set checkpoint for project {project}: {timestamp}")
    
    def initialize_checkpoint(
        self,
        project: str,
        initial_timestamp: Optional[datetime] = None,
        sync_type: str = 'backfill',
        conn: Optional[connection] = None
    ) -> None:
        """
        Initialize checkpoint for a new project.
        
        Only creates a checkpoint if one doesn't already exist.
        
        Args:
            project: Project key
            initial_timestamp: Initial checkpoint timestamp (defaults to epoch)
            sync_type: Type of sync operation (default: 'backfill')
            conn: Optional database connection (creates new if None)
        """
        # Use epoch time if no initial timestamp provided
        if initial_timestamp is None:
            initial_timestamp = datetime(1970, 1, 1)
        
        query = """
            INSERT INTO sync_checkpoints (
                project, last_updated_at, last_sync_at, sync_type
            ) VALUES (
                %s, %s, NOW(), %s
            )
            ON CONFLICT (project) DO NOTHING
        """
        
        params = (project, initial_timestamp, sync_type)
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                rowcount = cur.rowcount
        else:
            rowcount = self.db.execute_update(query, params)
        
        if rowcount > 0:
            logger.info(f"Initialized checkpoint for project {project}: {initial_timestamp}")
        else:
            logger.debug(f"Checkpoint already exists for project {project}")
    
    def get_all_checkpoints(
        self,
        conn: Optional[connection] = None
    ) -> List[Dict[str, Any]]:
        """
        Get all project checkpoints.
        
        Args:
            conn: Optional database connection (creates new if None)
            
        Returns:
            List of checkpoint records as dictionaries
        """
        query = """
            SELECT 
                project,
                last_updated_at,
                last_sync_at,
                sync_type,
                metadata
            FROM sync_checkpoints
            ORDER BY project
        """
        
        if conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return cur.fetchall()
        else:
            return self.db.execute_query(query)
