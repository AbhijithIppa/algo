"""
OpenSearch index management for JIRA issues.

This module provides the SearchIndex class for creating and managing
the OpenSearch index for JIRA issues, including index setup, mapping
definition, refresh operations, and indexing operations with error handling.
"""

import os
import logging
import queue
import threading
from typing import Optional, List, Dict, Any
from opensearchpy import OpenSearch, exceptions as opensearch_exceptions, helpers
from pybreaker import CircuitBreaker, CircuitBreakerError
from datetime import datetime


logger = logging.getLogger(__name__)


class SearchIndex:
    """
    Manages the OpenSearch index for JIRA issues.
    
    This class handles index creation with proper field mappings,
    index refresh operations, indexing operations with upsert semantics,
    bulk indexing, error handling with retry queue, and circuit breaker
    for connection failures.
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        index_name: Optional[str] = None,
        use_ssl: bool = False,
        verify_certs: bool = False,
        create_index: bool = True,
        max_retries: int = 3,
        circuit_breaker_fail_max: int = 5,
        circuit_breaker_timeout: int = 60
    ):
        """
        Initialize the SearchIndex with OpenSearch connection.
        
        Args:
            host: OpenSearch host (defaults to OPENSEARCH_HOST env var or 'localhost')
            port: OpenSearch port (defaults to OPENSEARCH_PORT env var or 9200)
            index_name: Index name (defaults to OPENSEARCH_INDEX_NAME env var or 'jira_issues')
            use_ssl: Whether to use SSL for connection
            verify_certs: Whether to verify SSL certificates
            create_index: Whether to create the index on initialization
            max_retries: Maximum number of retries for failed indexing operations
            circuit_breaker_fail_max: Number of failures before circuit breaker opens
            circuit_breaker_timeout: Seconds before circuit breaker attempts to close
        """
        self.host = host or os.getenv('OPENSEARCH_HOST', 'localhost')
        self.port = port or int(os.getenv('OPENSEARCH_PORT', '9200'))
        self.index_name = index_name or os.getenv('OPENSEARCH_INDEX_NAME', 'jira_issues')
        self.max_retries = max_retries
        
        # Initialize OpenSearch client
        self.client = OpenSearch(
            hosts=[{'host': self.host, 'port': self.port}],
            http_compress=True,
            use_ssl=use_ssl,
            verify_certs=verify_certs,
            ssl_assert_hostname=False,
            ssl_show_warn=False
        )
        
        # Initialize circuit breaker for connection failures
        self.circuit_breaker = CircuitBreaker(
            fail_max=circuit_breaker_fail_max,
            reset_timeout=circuit_breaker_timeout,
            name="opensearch_circuit_breaker"
        )
        
        # Initialize retry queue for failed indexing operations
        self.retry_queue: queue.Queue = queue.Queue()
        self._retry_lock = threading.Lock()
        
        logger.info(f"Initialized OpenSearch client for {self.host}:{self.port}")
        
        # Create index with mapping if requested
        if create_index:
            self.create_index_if_not_exists()
    
    def get_index_mapping(self) -> dict:
        """
        Define the index mapping with proper field types.
        
        Returns:
            Dictionary containing the index mapping configuration
        """
        return {
            "mappings": {
                "properties": {
                    "issue_id": {
                        "type": "keyword"
                    },
                    "project": {
                        "type": "keyword"
                    },
                    "type": {
                        "type": "keyword"
                    },
                    "summary": {
                        "type": "text",
                        "fields": {
                            "keyword": {
                                "type": "keyword",
                                "ignore_above": 256
                            }
                        }
                    },
                    "description": {
                        "type": "text"
                    },
                    "status": {
                        "type": "keyword"
                    },
                    "created_at": {
                        "type": "date"
                    },
                    "updated_at": {
                        "type": "date"
                    },
                    "reporter": {
                        "properties": {
                            "id": {
                                "type": "keyword"
                            },
                            "display_name": {
                                "type": "text",
                                "fields": {
                                    "keyword": {
                                        "type": "keyword",
                                        "ignore_above": 256
                                    }
                                }
                            },
                            "email": {
                                "type": "keyword"
                            }
                        }
                    },
                    "assignee": {
                        "properties": {
                            "id": {
                                "type": "keyword"
                            },
                            "display_name": {
                                "type": "text",
                                "fields": {
                                    "keyword": {
                                        "type": "keyword",
                                        "ignore_above": 256
                                    }
                                }
                            },
                            "email": {
                                "type": "keyword"
                            }
                        }
                    },
                    "labels": {
                        "type": "keyword"
                    },
                    "components": {
                        "type": "keyword"
                    },
                    "priority": {
                        "type": "keyword"
                    },
                    "resolution": {
                        "type": "keyword"
                    },
                    "sprint_ids": {
                        "type": "integer"
                    }
                }
            },
            "settings": {
                "number_of_shards": 1,
                "number_of_replicas": 0,
                "refresh_interval": "1s"
            }
        }
    
    def create_index_if_not_exists(self) -> bool:
        """
        Create the index with mapping if it doesn't already exist.
        
        Returns:
            True if index was created, False if it already existed
            
        Raises:
            opensearch_exceptions.OpenSearchException: If index creation fails
        """
        try:
            if self.client.indices.exists(index=self.index_name):
                logger.info(f"Index '{self.index_name}' already exists")
                return False
            
            # Create index with mapping
            mapping = self.get_index_mapping()
            self.client.indices.create(
                index=self.index_name,
                body=mapping
            )
            
            logger.info(f"Created index '{self.index_name}' with mapping")
            return True
            
        except opensearch_exceptions.RequestError as e:
            logger.error(f"Failed to create index '{self.index_name}': {e}")
            raise
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"OpenSearch error while creating index: {e}")
            raise
    
    def refresh(self) -> None:
        """
        Refresh the index to make recent changes visible for search.
        
        This method forces OpenSearch to refresh the index, making all
        recent indexing operations immediately searchable. Useful for
        testing and when immediate consistency is required.
        
        Raises:
            opensearch_exceptions.OpenSearchException: If refresh fails
        """
        try:
            self.client.indices.refresh(index=self.index_name)
            logger.debug(f"Refreshed index '{self.index_name}'")
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"Failed to refresh index '{self.index_name}': {e}")
            raise
    
    def delete_index(self) -> bool:
        """
        Delete the index.
        
        This method is primarily for testing and cleanup purposes.
        
        Returns:
            True if index was deleted, False if it didn't exist
            
        Raises:
            opensearch_exceptions.OpenSearchException: If deletion fails
        """
        try:
            if not self.client.indices.exists(index=self.index_name):
                logger.info(f"Index '{self.index_name}' does not exist")
                return False
            
            self.client.indices.delete(index=self.index_name)
            logger.info(f"Deleted index '{self.index_name}'")
            return True
            
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"Failed to delete index '{self.index_name}': {e}")
            raise
    
    def health_check(self) -> bool:
        """
        Check if OpenSearch is accessible and healthy.
        
        Returns:
            True if OpenSearch is accessible, False otherwise
        """
        try:
            health = self.client.cluster.health()
            logger.debug(f"OpenSearch cluster health: {health['status']}")
            return True
        except Exception as e:
            logger.error(f"OpenSearch health check failed: {e}")
            return False
    
    def _convert_issue_to_document(self, issue: Any) -> Dict[str, Any]:
        """
        Convert a NormalizedIssue to an OpenSearch document.
        
        Args:
            issue: NormalizedIssue object to convert
            
        Returns:
            Dictionary suitable for indexing in OpenSearch
        """
        # Extract sprint IDs from sprint history
        sprint_ids = [entry.sprint_id for entry in issue.sprint_history] if hasattr(issue, 'sprint_history') else []
        
        # Build document
        doc = {
            'issue_id': issue.issue_id,
            'project': issue.project,
            'type': issue.type,
            'summary': issue.summary,
            'description': issue.description,
            'status': issue.status,
            'created_at': issue.created_at.isoformat() if isinstance(issue.created_at, datetime) else issue.created_at,
            'updated_at': issue.updated_at.isoformat() if isinstance(issue.updated_at, datetime) else issue.updated_at,
            'reporter': {
                'id': issue.reporter.id,
                'display_name': issue.reporter.display_name,
                'email': issue.reporter.email
            },
            'labels': issue.labels,
            'components': issue.components,
            'priority': issue.priority,
            'resolution': issue.resolution,
            'sprint_ids': sprint_ids
        }
        
        # Add assignee if present
        if issue.assignee:
            doc['assignee'] = {
                'id': issue.assignee.id,
                'display_name': issue.assignee.display_name,
                'email': issue.assignee.email
            }
        
        return doc
    
    def index_issue(self, issue: Any, retry_count: int = 0) -> bool:
        """
        Index a single issue with upsert semantics.
        
        This method indexes an issue document in OpenSearch. If a document
        with the same issue_id already exists, it will be updated. The
        operation is protected by a circuit breaker and includes retry logic.
        
        Args:
            issue: NormalizedIssue object to index
            retry_count: Current retry attempt (used internally)
            
        Returns:
            True if indexing succeeded, False otherwise
            
        Raises:
            CircuitBreakerError: If circuit breaker is open
        """
        try:
            # Convert issue to document
            doc = self._convert_issue_to_document(issue)
            
            # Index with circuit breaker protection
            @self.circuit_breaker
            def _index():
                return self.client.index(
                    index=self.index_name,
                    id=issue.issue_id,  # Use issue_id as document ID for upsert semantics
                    body=doc,
                    refresh=False  # Don't force refresh for performance
                )
            
            result = _index()
            logger.debug(f"Indexed issue {issue.issue_id}: {result['result']}")
            return True
            
        except CircuitBreakerError:
            logger.error(f"Circuit breaker open, cannot index issue {issue.issue_id}")
            # Add to retry queue
            self._add_to_retry_queue(issue, retry_count)
            return False
            
        except opensearch_exceptions.ConnectionError as e:
            logger.error(f"Connection error indexing issue {issue.issue_id}: {e}")
            # Add to retry queue if retries remaining
            if retry_count < self.max_retries:
                self._add_to_retry_queue(issue, retry_count)
            return False
            
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"OpenSearch error indexing issue {issue.issue_id}: {e}")
            # Add to retry queue if retries remaining
            if retry_count < self.max_retries:
                self._add_to_retry_queue(issue, retry_count)
            return False
            
        except Exception as e:
            logger.error(f"Unexpected error indexing issue {issue.issue_id}: {e}")
            # Add to retry queue if retries remaining
            if retry_count < self.max_retries:
                self._add_to_retry_queue(issue, retry_count)
            return False
    
    def bulk_index_issues(self, issues: List[Any]) -> Dict[str, int]:
        """
        Index multiple issues in a single bulk operation.
        
        This method uses OpenSearch's bulk API for efficient batch indexing.
        Failed items are automatically added to the retry queue.
        
        Args:
            issues: List of NormalizedIssue objects to index
            
        Returns:
            Dictionary with 'success' and 'failed' counts
            
        Raises:
            CircuitBreakerError: If circuit breaker is open
        """
        if not issues:
            return {'success': 0, 'failed': 0}
        
        try:
            # Prepare bulk actions
            actions = []
            for issue in issues:
                doc = self._convert_issue_to_document(issue)
                actions.append({
                    '_index': self.index_name,
                    '_id': issue.issue_id,  # Use issue_id for upsert semantics
                    '_source': doc
                })
            
            # Execute bulk operation with circuit breaker protection
            @self.circuit_breaker
            def _bulk_index():
                return helpers.bulk(
                    self.client,
                    actions,
                    raise_on_error=False,  # Don't raise on individual failures
                    raise_on_exception=False
                )
            
            success_count, errors = _bulk_index()
            
            # Process errors and add failed items to retry queue
            failed_count = 0
            if errors:
                for error in errors:
                    failed_count += 1
                    # Find the corresponding issue
                    if 'index' in error and '_id' in error['index']:
                        issue_id = error['index']['_id']
                        issue = next((i for i in issues if i.issue_id == issue_id), None)
                        if issue:
                            logger.warning(f"Failed to index issue {issue_id} in bulk: {error}")
                            self._add_to_retry_queue(issue, 0)
            
            logger.info(f"Bulk indexed {success_count} issues, {failed_count} failed")
            return {'success': success_count, 'failed': failed_count}
            
        except CircuitBreakerError:
            logger.error("Circuit breaker open, cannot perform bulk indexing")
            # Add all issues to retry queue
            for issue in issues:
                self._add_to_retry_queue(issue, 0)
            return {'success': 0, 'failed': len(issues)}
            
        except Exception as e:
            logger.error(f"Unexpected error during bulk indexing: {e}")
            # Add all issues to retry queue
            for issue in issues:
                self._add_to_retry_queue(issue, 0)
            return {'success': 0, 'failed': len(issues)}
    
    def _add_to_retry_queue(self, issue: Any, retry_count: int) -> None:
        """
        Add a failed issue to the retry queue.
        
        Args:
            issue: NormalizedIssue object that failed to index
            retry_count: Current retry attempt count
        """
        with self._retry_lock:
            if retry_count < self.max_retries:
                self.retry_queue.put({
                    'issue': issue,
                    'retry_count': retry_count + 1,
                    'timestamp': datetime.now()
                })
                logger.debug(f"Added issue {issue.issue_id} to retry queue (attempt {retry_count + 1}/{self.max_retries})")
            else:
                logger.error(f"Issue {issue.issue_id} exceeded max retries ({self.max_retries}), dropping")
    
    def process_retry_queue(self, max_items: Optional[int] = None) -> Dict[str, int]:
        """
        Process items in the retry queue.
        
        This method attempts to re-index issues that previously failed.
        It should be called periodically to retry failed operations.
        
        Args:
            max_items: Maximum number of items to process (None for all)
            
        Returns:
            Dictionary with 'processed', 'success', and 'failed' counts
        """
        processed = 0
        success = 0
        failed = 0
        
        with self._retry_lock:
            items_to_process = []
            
            # Get items from queue
            while not self.retry_queue.empty():
                if max_items and processed >= max_items:
                    break
                try:
                    item = self.retry_queue.get_nowait()
                    items_to_process.append(item)
                    processed += 1
                except queue.Empty:
                    break
        
        # Process items outside the lock
        for item in items_to_process:
            issue = item['issue']
            retry_count = item['retry_count']
            
            if self.index_issue(issue, retry_count):
                success += 1
            else:
                failed += 1
        
        if processed > 0:
            logger.info(f"Processed {processed} items from retry queue: {success} succeeded, {failed} failed")
        
        return {
            'processed': processed,
            'success': success,
            'failed': failed
        }
    
    def get_retry_queue_size(self) -> int:
        """
        Get the current size of the retry queue.
        
        Returns:
            Number of items in the retry queue
        """
        return self.retry_queue.qsize()
    
    def clear_retry_queue(self) -> int:
        """
        Clear all items from the retry queue.
        
        Returns:
            Number of items cleared
        """
        count = 0
        with self._retry_lock:
            while not self.retry_queue.empty():
                try:
                    self.retry_queue.get_nowait()
                    count += 1
                except queue.Empty:
                    break
        
        logger.info(f"Cleared {count} items from retry queue")
        return count
    
    def search(
        self,
        query_text: Optional[str] = None,
        project: Optional[str] = None,
        status: Optional[str] = None,
        assignee_id: Optional[str] = None,
        sprint_id: Optional[int] = None,
        labels: Optional[List[str]] = None,
        from_: int = 0,
        size: int = 10
    ) -> Dict[str, Any]:
        """
        Search for issues with full-text search and filtering.
        
        This method provides comprehensive search capabilities including:
        - Full-text search on summary and description fields
        - Filtering by project, status, assignee, sprint, and labels
        - Pagination support
        
        Args:
            query_text: Text to search in summary and description fields
            project: Filter by project key
            status: Filter by status
            assignee_id: Filter by assignee ID
            sprint_id: Filter by sprint ID
            labels: Filter by labels (issues must have all specified labels)
            from_: Starting offset for pagination (default: 0)
            size: Number of results to return (default: 10)
            
        Returns:
            Dictionary containing search results with structure:
            {
                'hits': {
                    'total': {'value': int},
                    'hits': [{'_id': str, '_source': dict, '_score': float}, ...]
                },
                'took': int (milliseconds)
            }
            
        Raises:
            opensearch_exceptions.OpenSearchException: If search fails
        """
        try:
            # Build the query using bool query for complex queries
            query_builder = self._build_search_query(
                query_text=query_text,
                project=project,
                status=status,
                assignee_id=assignee_id,
                sprint_id=sprint_id,
                labels=labels
            )
            
            # Execute search with pagination
            response = self.client.search(
                index=self.index_name,
                body={
                    'query': query_builder,
                    'from': from_,
                    'size': size,
                    'sort': [
                        {'updated_at': {'order': 'desc'}}  # Sort by most recently updated
                    ]
                }
            )
            
            logger.debug(
                f"Search completed: {response['hits']['total']['value']} results "
                f"in {response['took']}ms"
            )
            
            return response
            
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"Search failed: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during search: {e}")
            raise
    
    def _build_search_query(
        self,
        query_text: Optional[str] = None,
        project: Optional[str] = None,
        status: Optional[str] = None,
        assignee_id: Optional[str] = None,
        sprint_id: Optional[int] = None,
        labels: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Build a complex search query using bool queries.
        
        This method constructs an OpenSearch bool query that combines:
        - Full-text search (must clause with match queries)
        - Term filters (filter clause for exact matches)
        
        Args:
            query_text: Text to search in summary and description
            project: Filter by project key
            status: Filter by status
            assignee_id: Filter by assignee ID
            sprint_id: Filter by sprint ID
            labels: Filter by labels
            
        Returns:
            Dictionary containing the OpenSearch query DSL
        """
        bool_query = {
            'bool': {
                'must': [],
                'filter': []
            }
        }
        
        # Add full-text search on summary and description
        if query_text:
            bool_query['bool']['must'].append({
                'multi_match': {
                    'query': query_text,
                    'fields': ['summary^2', 'description'],  # Boost summary matches
                    'type': 'best_fields',
                    'operator': 'or'
                }
            })
        
        # Add term filters for exact matches
        if project:
            bool_query['bool']['filter'].append({
                'term': {'project': project}
            })
        
        if status:
            bool_query['bool']['filter'].append({
                'term': {'status': status}
            })
        
        if assignee_id:
            bool_query['bool']['filter'].append({
                'term': {'assignee.id': assignee_id}
            })
        
        if sprint_id:
            bool_query['bool']['filter'].append({
                'term': {'sprint_ids': sprint_id}
            })
        
        if labels:
            # All specified labels must be present
            for label in labels:
                bool_query['bool']['filter'].append({
                    'term': {'labels': label}
                })
        
        # If no conditions specified, match all
        if not bool_query['bool']['must'] and not bool_query['bool']['filter']:
            return {'match_all': {}}
        
        # If only filters (no full-text search), remove empty must clause
        if not bool_query['bool']['must']:
            del bool_query['bool']['must']
        
        return bool_query
    
    def search_by_text(
        self,
        query_text: str,
        from_: int = 0,
        size: int = 10
    ) -> Dict[str, Any]:
        """
        Perform full-text search on summary and description fields.
        
        This is a convenience method for simple text searches without filters.
        
        Args:
            query_text: Text to search for
            from_: Starting offset for pagination
            size: Number of results to return
            
        Returns:
            Dictionary containing search results
        """
        return self.search(query_text=query_text, from_=from_, size=size)
    
    def filter_issues(
        self,
        project: Optional[str] = None,
        status: Optional[str] = None,
        assignee_id: Optional[str] = None,
        sprint_id: Optional[int] = None,
        labels: Optional[List[str]] = None,
        from_: int = 0,
        size: int = 10
    ) -> Dict[str, Any]:
        """
        Filter issues by specific criteria without full-text search.
        
        This is a convenience method for filtering without text search.
        
        Args:
            project: Filter by project key
            status: Filter by status
            assignee_id: Filter by assignee ID
            sprint_id: Filter by sprint ID
            labels: Filter by labels
            from_: Starting offset for pagination
            size: Number of results to return
            
        Returns:
            Dictionary containing filtered results
        """
        return self.search(
            project=project,
            status=status,
            assignee_id=assignee_id,
            sprint_id=sprint_id,
            labels=labels,
            from_=from_,
            size=size
        )
    
    def count_issues(
        self,
        query_text: Optional[str] = None,
        project: Optional[str] = None,
        status: Optional[str] = None,
        assignee_id: Optional[str] = None,
        sprint_id: Optional[int] = None,
        labels: Optional[List[str]] = None
    ) -> int:
        """
        Count issues matching the search criteria without retrieving documents.
        
        This method is more efficient than search() when you only need the count.
        
        Args:
            query_text: Text to search in summary and description
            project: Filter by project key
            status: Filter by status
            assignee_id: Filter by assignee ID
            sprint_id: Filter by sprint ID
            labels: Filter by labels
            
        Returns:
            Number of matching issues
            
        Raises:
            opensearch_exceptions.OpenSearchException: If count fails
        """
        try:
            query_builder = self._build_search_query(
                query_text=query_text,
                project=project,
                status=status,
                assignee_id=assignee_id,
                sprint_id=sprint_id,
                labels=labels
            )
            
            response = self.client.count(
                index=self.index_name,
                body={'query': query_builder}
            )
            
            count = response['count']
            logger.debug(f"Count query returned {count} results")
            return count
            
        except opensearch_exceptions.OpenSearchException as e:
            logger.error(f"Count query failed: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error during count: {e}")
            raise
    
    def close(self) -> None:
        """Close the OpenSearch client connection."""
        if self.client:
            self.client.close()
            logger.info("Closed OpenSearch client connection")
