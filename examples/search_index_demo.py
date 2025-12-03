"""
Demo script for SearchIndex class.

This script demonstrates how to initialize and use the SearchIndex class
for managing OpenSearch indices for JIRA issues.
"""

import logging
from src.search.search_index import SearchIndex

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def main():
    """Demonstrate SearchIndex usage."""
    
    logger.info("=== SearchIndex Demo ===")
    
    # Initialize SearchIndex (will create index if it doesn't exist)
    logger.info("\n1. Initializing SearchIndex...")
    search_index = SearchIndex(
        host='localhost',
        port=9200,
        index_name='jira_issues_demo',
        create_index=True
    )
    
    # Check OpenSearch health
    logger.info("\n2. Checking OpenSearch health...")
    if search_index.health_check():
        logger.info("✓ OpenSearch is healthy and accessible")
    else:
        logger.error("✗ OpenSearch is not accessible")
        return
    
    # Display index mapping
    logger.info("\n3. Index mapping configuration:")
    mapping = search_index.get_index_mapping()
    logger.info(f"Number of fields: {len(mapping['mappings']['properties'])}")
    logger.info("Field types:")
    for field, config in mapping['mappings']['properties'].items():
        field_type = config.get('type', 'nested')
        logger.info(f"  - {field}: {field_type}")
    
    # Refresh the index
    logger.info("\n4. Refreshing index...")
    try:
        search_index.refresh()
        logger.info("✓ Index refreshed successfully")
    except Exception as e:
        logger.error(f"✗ Failed to refresh index: {e}")
    
    # Clean up (optional - uncomment to delete the demo index)
    # logger.info("\n5. Cleaning up demo index...")
    # if search_index.delete_index():
    #     logger.info("✓ Demo index deleted")
    
    # Close connection
    logger.info("\n6. Closing connection...")
    search_index.close()
    logger.info("✓ Connection closed")
    
    logger.info("\n=== Demo Complete ===")


if __name__ == '__main__':
    main()
