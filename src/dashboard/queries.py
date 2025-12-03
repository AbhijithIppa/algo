"""
Dashboard Query Layer.

This module provides the DashboardQueries class for retrieving
aggregated metrics and KPIs for dashboard visualization.
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from contextlib import contextmanager
import time

from src.storage.db import DatabaseConnection, get_db
from src.signals.cycle_time import CycleTimeComputer
from src.signals.blocked_time import BlockedTimeComputer
from src.signals.reopen_rate import ReopenRateComputer
from src.signals.untriaged_backlog import UntriagedBacklogComputer
from src.signals.assignee_throughput import AssigneeThroughputComputer
from src.signals.stalled_tickets import StalledTicketsComputer

logger = logging.getLogger(__name__)


class QueryTimeoutError(Exception):
    """Raised when a query exceeds the timeout threshold."""
    pass


class DashboardQueries:
    """
    Dashboard query layer for retrieving aggregated metrics.
    
    Provides methods for fetching top-row metrics, per-assignee metrics,
    and risk metrics with support for filtering by sprint and assignee.
    
    Requirements: 15.1, 15.2, 15.3, 15.4, 15.5
    """
    
    def __init__(
        self,
        db: Optional[DatabaseConnection] = None,
        query_timeout: float = 30.0,
        cache_ttl: int = 300
    ):
        """
        Initialize the DashboardQueries.
        
        Args:
            db: DatabaseConnection instance (uses global instance if None)
            query_timeout: Query timeout in seconds (default: 30.0)
            cache_ttl: Cache time-to-live in seconds (default: 300)
        """
        self.db = db or get_db()
        self.query_timeout = query_timeout
        self.cache_ttl = cache_ttl
        
        # Initialize signal computers
        self.cycle_time_computer = CycleTimeComputer(self.db)
        self.blocked_time_computer = BlockedTimeComputer(self.db)
        self.reopen_rate_computer = ReopenRateComputer(self.db)
        self.untriaged_computer = UntriagedBacklogComputer(self.db)
        self.throughput_computer = AssigneeThroughputComputer(self.db)
        self.stalled_computer = StalledTicketsComputer(self.db)
        
        # Simple in-memory cache
        self._cache: Dict[str, tuple[Any, float]] = {}
        
        logger.info(
            f"DashboardQueries initialized with timeout={query_timeout}s, "
            f"cache_ttl={cache_ttl}s"
        )
    
    def _get_cache_key(self, method_name: str, **kwargs) -> str:
        """
        Generate cache key from method name and parameters.
        
        Args:
            method_name: Name of the method
            **kwargs: Method parameters
        
        Returns:
            Cache key string
        """
        # Sort kwargs for consistent key generation
        params = sorted(kwargs.items())
        params_str = "_".join(f"{k}={v}" for k, v in params if v is not None)
        return f"{method_name}_{params_str}"
    
    def _get_from_cache(self, cache_key: str) -> Optional[Any]:
        """
        Get value from cache if not expired.
        
        Args:
            cache_key: Cache key
        
        Returns:
            Cached value or None if not found or expired
        """
        if cache_key in self._cache:
            value, timestamp = self._cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                logger.debug(f"Cache hit: {cache_key}")
                return value
            else:
                # Remove expired entry
                del self._cache[cache_key]
                logger.debug(f"Cache expired: {cache_key}")
        return None
    
    def _set_cache(self, cache_key: str, value: Any) -> None:
        """
        Store value in cache with current timestamp.
        
        Args:
            cache_key: Cache key
            value: Value to cache
        """
        self._cache[cache_key] = (value, time.time())
        logger.debug(f"Cache set: {cache_key}")
    
    def clear_cache(self) -> None:
        """Clear all cached data."""
        self._cache.clear()
        logger.info("Cache cleared")
    
    @contextmanager
    def _with_timeout(self, operation_name: str):
        """
        Context manager for query timeout handling.
        
        Args:
            operation_name: Name of the operation for logging
        
        Yields:
            None
        
        Raises:
            QueryTimeoutError: If operation exceeds timeout
        """
        start_time = time.time()
        exception_to_raise = None
        try:
            yield
        finally:
            elapsed = time.time() - start_time
            if elapsed > self.query_timeout:
                logger.warning(
                    f"{operation_name} exceeded timeout: {elapsed:.2f}s > {self.query_timeout}s"
                )
                exception_to_raise = QueryTimeoutError(
                    f"{operation_name} exceeded timeout ({elapsed:.2f}s)"
                )
            else:
                logger.debug(f"{operation_name} completed in {elapsed:.2f}s")
        
        if exception_to_raise:
            raise exception_to_raise
    
    def get_top_row_metrics(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        assignee_id: Optional[str] = None,
        window_days: int = 30
    ) -> Dict[str, Any]:
        """
        Get top-row dashboard metrics.
        
        Returns:
        - Untriaged issue count
        - Average cycle time for the last N days
        - Blocked hours per week
        - Reopen rate percentage
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            assignee_id: Optional assignee ID to filter by
            window_days: Number of days for time window (default: 30)
        
        Returns:
            Dictionary with top-row metrics
        
        Requirements: 15.1, 15.4, 15.5
        """
        # Check cache
        cache_key = self._get_cache_key(
            "get_top_row_metrics",
            project=project,
            sprint_id=sprint_id,
            assignee_id=assignee_id,
            window_days=window_days
        )
        cached = self._get_from_cache(cache_key)
        if cached is not None:
            return cached
        
        logger.info(
            f"Computing top-row metrics: project={project}, "
            f"sprint_id={sprint_id}, assignee_id={assignee_id}, "
            f"window_days={window_days}"
        )
        
        try:
            with self._with_timeout("get_top_row_metrics"):
                # Calculate time window
                window_end = datetime.now()
                window_start = window_end - timedelta(days=window_days)
                
                # Get untriaged count
                untriaged_signal = self.untriaged_computer.compute_count(project=project)
                untriaged_count = int(untriaged_signal.value) if untriaged_signal else 0
                
                # Get average cycle time
                avg_cycle_time_signal = self.cycle_time_computer.compute_average(
                    project=project,
                    window_start=window_start,
                    window_end=window_end
                )
                avg_cycle_time_hours = (
                    float(avg_cycle_time_signal.value) if avg_cycle_time_signal else 0.0
                )
                
                # Get blocked hours per week
                blocked_hours_per_week = self._compute_blocked_hours_per_week(
                    project=project,
                    sprint_id=sprint_id,
                    assignee_id=assignee_id,
                    window_days=window_days
                )
                
                # Get reopen rate
                reopen_rate_signals = self.reopen_rate_computer.compute(
                    project=project,
                    window_start=window_start,
                    window_end=window_end
                )
                reopen_rate_pct = (
                    float(reopen_rate_signals[0].value) if reopen_rate_signals else 0.0
                )
                
                metrics = {
                    'untriaged_count': untriaged_count,
                    'avg_cycle_time_hours': round(avg_cycle_time_hours, 2),
                    'blocked_hours_per_week': round(blocked_hours_per_week, 2),
                    'reopen_rate_pct': round(reopen_rate_pct, 2),
                    'window_start': window_start.isoformat(),
                    'window_end': window_end.isoformat(),
                    'filters': {
                        'project': project,
                        'sprint_id': sprint_id,
                        'assignee_id': assignee_id
                    }
                }
                
                # Cache the result
                self._set_cache(cache_key, metrics)
                
                logger.info(f"Top-row metrics computed: {metrics}")
                return metrics
                
        except QueryTimeoutError:
            # Try to return cached data even if expired
            logger.warning("Query timeout, attempting to return stale cache")
            if cache_key in self._cache:
                value, _ = self._cache[cache_key]
                return value
            raise
        except Exception as e:
            logger.error(f"Error computing top-row metrics: {e}", exc_info=True)
            raise
    
    def _compute_blocked_hours_per_week(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        assignee_id: Optional[str] = None,
        window_days: int = 30
    ) -> float:
        """
        Compute average blocked hours per week.
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            assignee_id: Optional assignee ID to filter by
            window_days: Number of days for time window
        
        Returns:
            Average blocked hours per week
        """
        window_end = datetime.now()
        window_start = window_end - timedelta(days=window_days)
        
        # Build query to sum blocked time
        query = """
            WITH status_periods AS (
                SELECT 
                    c.issue_id,
                    c.at AS start_time,
                    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
                    c.to_val AS status
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
                  AND c.at >= %s
                  AND c.at <= %s
        """
        
        params = [window_start, window_end]
        
        # Add filters
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        if sprint_id:
            query += """
                AND EXISTS (
                    SELECT 1 FROM issue_sprint_history ish
                    WHERE ish.issue_id = i.issue_id
                      AND ish.sprint_id = %s
                )
            """
            params.append(sprint_id)
        
        if assignee_id:
            query += " AND i.assignee_id = %s"
            params.append(assignee_id)
        
        query += """
            )
            SELECT 
                COALESCE(
                    SUM(
                        EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600
                    ),
                    0
                ) AS total_blocked_hours
            FROM status_periods
            WHERE status = 'Blocked'
        """
        
        results = self.db.execute_query(query, tuple(params))
        total_blocked_hours = float(results[0]['total_blocked_hours']) if results else 0.0
        
        # Convert to hours per week
        weeks = window_days / 7.0
        blocked_hours_per_week = total_blocked_hours / weeks if weeks > 0 else 0.0
        
        return blocked_hours_per_week
    
    def get_per_assignee_metrics(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        throughput_window_days: int = 14,
        stalled_days_threshold: int = 7
    ) -> List[Dict[str, Any]]:
        """
        Get per-assignee metrics.
        
        Returns:
        - Throughput (resolved issues in last N days)
        - Stalled ticket count (no updates for M+ days)
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            throughput_window_days: Days for throughput calculation (default: 14)
            stalled_days_threshold: Days threshold for stalled tickets (default: 7)
        
        Returns:
            List of dictionaries with per-assignee metrics
        
        Requirements: 15.2, 15.4, 15.5
        """
        # Check cache
        cache_key = self._get_cache_key(
            "get_per_assignee_metrics",
            project=project,
            sprint_id=sprint_id,
            throughput_window_days=throughput_window_days,
            stalled_days_threshold=stalled_days_threshold
        )
        cached = self._get_from_cache(cache_key)
        if cached is not None:
            return cached
        
        logger.info(
            f"Computing per-assignee metrics: project={project}, "
            f"sprint_id={sprint_id}, throughput_window_days={throughput_window_days}, "
            f"stalled_days_threshold={stalled_days_threshold}"
        )
        
        try:
            with self._with_timeout("get_per_assignee_metrics"):
                # Calculate time window for throughput
                window_end = datetime.now()
                window_start = window_end - timedelta(days=throughput_window_days)
                
                # Get throughput by assignee
                throughput_signals = self.throughput_computer.compute(
                    project=project,
                    window_start=window_start,
                    window_end=window_end
                )
                
                # Get stalled tickets by assignee
                stalled_signals = self.stalled_computer.compute(
                    project=project,
                    days_threshold=stalled_days_threshold
                )
                
                # Combine metrics by assignee
                assignee_metrics = {}
                
                # Add throughput data
                for signal in throughput_signals:
                    assignee_id = signal.metadata.get('assignee_id')
                    assignee_name = signal.metadata.get('assignee_name')
                    
                    if assignee_id:
                        assignee_metrics[assignee_id] = {
                            'assignee_id': assignee_id,
                            'assignee_name': assignee_name,
                            'throughput': int(signal.value),
                            'stalled_count': 0
                        }
                
                # Add stalled ticket counts
                stalled_by_assignee = {}
                for signal in stalled_signals:
                    assignee_name = signal.metadata.get('assignee_name')
                    assignee_id = signal.metadata.get('assignee_id', assignee_name)
                    
                    if assignee_id:
                        stalled_by_assignee[assignee_id] = stalled_by_assignee.get(assignee_id, 0) + 1
                
                # Update stalled counts
                for assignee_id, count in stalled_by_assignee.items():
                    if assignee_id in assignee_metrics:
                        assignee_metrics[assignee_id]['stalled_count'] = count
                    else:
                        # Assignee has stalled tickets but no throughput
                        assignee_metrics[assignee_id] = {
                            'assignee_id': assignee_id,
                            'assignee_name': assignee_id,  # Use ID as name if not found
                            'throughput': 0,
                            'stalled_count': count
                        }
                
                # Apply sprint filter if specified
                if sprint_id:
                    assignee_metrics = self._filter_by_sprint(
                        assignee_metrics,
                        sprint_id,
                        project
                    )
                
                # Convert to list and sort by throughput descending
                metrics_list = sorted(
                    assignee_metrics.values(),
                    key=lambda x: x['throughput'],
                    reverse=True
                )
                
                # Cache the result
                self._set_cache(cache_key, metrics_list)
                
                logger.info(f"Per-assignee metrics computed for {len(metrics_list)} assignees")
                return metrics_list
                
        except QueryTimeoutError:
            # Try to return cached data even if expired
            logger.warning("Query timeout, attempting to return stale cache")
            if cache_key in self._cache:
                value, _ = self._cache[cache_key]
                return value
            raise
        except Exception as e:
            logger.error(f"Error computing per-assignee metrics: {e}", exc_info=True)
            raise
    
    def _filter_by_sprint(
        self,
        assignee_metrics: Dict[str, Dict[str, Any]],
        sprint_id: int,
        project: Optional[str] = None
    ) -> Dict[str, Dict[str, Any]]:
        """
        Filter assignee metrics to only include assignees with issues in the sprint.
        
        Args:
            assignee_metrics: Dictionary of assignee metrics
            sprint_id: Sprint ID to filter by
            project: Optional project key
        
        Returns:
            Filtered assignee metrics dictionary
        """
        # Query for assignees with issues in the sprint
        query = """
            SELECT DISTINCT i.assignee_id
            FROM issues i
            INNER JOIN issue_sprint_history ish ON i.issue_id = ish.issue_id
            WHERE ish.sprint_id = %s
              AND i.assignee_id IS NOT NULL
        """
        
        params = [sprint_id]
        
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        results = self.db.execute_query(query, tuple(params))
        sprint_assignees = {row['assignee_id'] for row in results}
        
        # Filter metrics
        filtered_metrics = {
            assignee_id: metrics
            for assignee_id, metrics in assignee_metrics.items()
            if assignee_id in sprint_assignees
        }
        
        return filtered_metrics
    
    def get_risk_metrics(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        assignee_id: Optional[str] = None,
        limit: int = 10
    ) -> Dict[str, Any]:
        """
        Get risk metrics for the dashboard.
        
        Returns:
        - Issues blocked by unresolved blockers
        - Top N longest-blocked issues
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            assignee_id: Optional assignee ID to filter by
            limit: Maximum number of longest-blocked issues to return (default: 10)
        
        Returns:
            Dictionary with risk metrics
        
        Requirements: 15.3, 15.4, 15.5
        """
        # Check cache
        cache_key = self._get_cache_key(
            "get_risk_metrics",
            project=project,
            sprint_id=sprint_id,
            assignee_id=assignee_id,
            limit=limit
        )
        cached = self._get_from_cache(cache_key)
        if cached is not None:
            return cached
        
        logger.info(
            f"Computing risk metrics: project={project}, "
            f"sprint_id={sprint_id}, assignee_id={assignee_id}, limit={limit}"
        )
        
        try:
            with self._with_timeout("get_risk_metrics"):
                # Get blocked issues
                blocked_issues = self._get_blocked_issues(
                    project=project,
                    sprint_id=sprint_id,
                    assignee_id=assignee_id
                )
                
                # Get longest-blocked issues
                longest_blocked = self._get_longest_blocked_issues(
                    project=project,
                    sprint_id=sprint_id,
                    assignee_id=assignee_id,
                    limit=limit
                )
                
                metrics = {
                    'blocked_issues_count': len(blocked_issues),
                    'blocked_issues': blocked_issues,
                    'longest_blocked': longest_blocked,
                    'filters': {
                        'project': project,
                        'sprint_id': sprint_id,
                        'assignee_id': assignee_id
                    }
                }
                
                # Cache the result
                self._set_cache(cache_key, metrics)
                
                logger.info(
                    f"Risk metrics computed: {len(blocked_issues)} blocked issues, "
                    f"{len(longest_blocked)} longest-blocked"
                )
                return metrics
                
        except QueryTimeoutError:
            # Try to return cached data even if expired
            logger.warning("Query timeout, attempting to return stale cache")
            if cache_key in self._cache:
                value, _ = self._cache[cache_key]
                return value
            raise
        except Exception as e:
            logger.error(f"Error computing risk metrics: {e}", exc_info=True)
            raise
    
    def _get_blocked_issues(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        assignee_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get issues currently in Blocked status.
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            assignee_id: Optional assignee ID to filter by
        
        Returns:
            List of blocked issue details
        """
        query = """
            SELECT 
                i.issue_id,
                i.summary,
                i.status,
                i.assignee_id,
                i.assignee_name,
                i.priority,
                i.updated_at,
                EXTRACT(DAY FROM (NOW() - i.updated_at)) AS days_blocked
            FROM issues i
            WHERE i.status = 'Blocked'
        """
        
        params = []
        
        # Add filters
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        if sprint_id:
            query += """
                AND EXISTS (
                    SELECT 1 FROM issue_sprint_history ish
                    WHERE ish.issue_id = i.issue_id
                      AND ish.sprint_id = %s
                )
            """
            params.append(sprint_id)
        
        if assignee_id:
            query += " AND i.assignee_id = %s"
            params.append(assignee_id)
        
        query += """
            ORDER BY i.updated_at ASC
        """
        
        results = self.db.execute_query(query, tuple(params))
        return results
    
    def _get_longest_blocked_issues(
        self,
        project: Optional[str] = None,
        sprint_id: Optional[int] = None,
        assignee_id: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Get issues with the longest total blocked time.
        
        Args:
            project: Optional project key to filter by
            sprint_id: Optional sprint ID to filter by
            assignee_id: Optional assignee ID to filter by
            limit: Maximum number of issues to return
        
        Returns:
            List of issue details with blocked time
        """
        query = """
            WITH status_periods AS (
                SELECT 
                    c.issue_id,
                    c.at AS start_time,
                    LEAD(c.at) OVER (PARTITION BY c.issue_id ORDER BY c.at) AS end_time,
                    c.to_val AS status
                FROM changelogs c
                INNER JOIN issues i ON c.issue_id = i.issue_id
                WHERE c.field = 'status'
        """
        
        params = []
        
        # Add filters
        if project:
            query += " AND i.project = %s"
            params.append(project)
        
        if sprint_id:
            query += """
                AND EXISTS (
                    SELECT 1 FROM issue_sprint_history ish
                    WHERE ish.issue_id = i.issue_id
                      AND ish.sprint_id = %s
                )
            """
            params.append(sprint_id)
        
        if assignee_id:
            query += " AND i.assignee_id = %s"
            params.append(assignee_id)
        
        query += """
            ),
            blocked_times AS (
                SELECT 
                    issue_id,
                    SUM(
                        EXTRACT(EPOCH FROM (COALESCE(end_time, NOW()) - start_time)) / 3600
                    ) AS total_blocked_hours
                FROM status_periods
                WHERE status = 'Blocked'
                GROUP BY issue_id
            )
            SELECT 
                i.issue_id,
                i.summary,
                i.status,
                i.assignee_id,
                i.assignee_name,
                i.priority,
                bt.total_blocked_hours,
                ROUND(bt.total_blocked_hours / 24.0, 1) AS total_blocked_days
            FROM blocked_times bt
            INNER JOIN issues i ON bt.issue_id = i.issue_id
            ORDER BY bt.total_blocked_hours DESC
            LIMIT %s
        """
        
        params.append(limit)
        
        results = self.db.execute_query(query, tuple(params))
        return results
    
    def get_sprint_summary(
        self,
        sprint_id: int,
        project: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get comprehensive summary for a specific sprint.
        
        Args:
            sprint_id: Sprint ID
            project: Optional project key to filter by
        
        Returns:
            Dictionary with sprint summary metrics
        """
        logger.info(f"Computing sprint summary: sprint_id={sprint_id}, project={project}")
        
        try:
            with self._with_timeout("get_sprint_summary"):
                # Get sprint details
                sprint_query = """
                    SELECT 
                        sprint_id,
                        name,
                        start_date,
                        end_date,
                        state,
                        goal
                    FROM sprints
                    WHERE sprint_id = %s
                """
                
                sprint_results = self.db.execute_query(sprint_query, (sprint_id,))
                if not sprint_results:
                    raise ValueError(f"Sprint {sprint_id} not found")
                
                sprint_info = sprint_results[0]
                
                # Get issue counts by status
                status_query = """
                    SELECT 
                        i.status,
                        COUNT(*) AS count
                    FROM issues i
                    INNER JOIN issue_sprint_history ish ON i.issue_id = ish.issue_id
                    WHERE ish.sprint_id = %s
                """
                
                params = [sprint_id]
                
                if project:
                    status_query += " AND i.project = %s"
                    params.append(project)
                
                status_query += """
                    GROUP BY i.status
                    ORDER BY i.status
                """
                
                status_results = self.db.execute_query(status_query, tuple(params))
                status_counts = {row['status']: int(row['count']) for row in status_results}
                
                # Get top-row metrics for the sprint
                top_row = self.get_top_row_metrics(
                    project=project,
                    sprint_id=sprint_id
                )
                
                # Get per-assignee metrics for the sprint
                per_assignee = self.get_per_assignee_metrics(
                    project=project,
                    sprint_id=sprint_id
                )
                
                # Get risk metrics for the sprint
                risk = self.get_risk_metrics(
                    project=project,
                    sprint_id=sprint_id
                )
                
                summary = {
                    'sprint_info': sprint_info,
                    'status_counts': status_counts,
                    'total_issues': sum(status_counts.values()),
                    'top_row_metrics': top_row,
                    'per_assignee_metrics': per_assignee,
                    'risk_metrics': risk
                }
                
                logger.info(f"Sprint summary computed for sprint {sprint_id}")
                return summary
                
        except Exception as e:
            logger.error(f"Error computing sprint summary: {e}", exc_info=True)
            raise
