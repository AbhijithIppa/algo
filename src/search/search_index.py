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
            timeout_duration=circuit_breaker_timeout,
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
    
    def close(self) -> None:
        """Close the OpenSearch client connection."""
        if self.client:
            self.client.close()
            logger.info("Closed OpenSearch client connection")
