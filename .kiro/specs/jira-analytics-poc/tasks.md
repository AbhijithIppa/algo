# Implementation Plan

- [x] 1. Set up project structure and dependencies
  - Create Python project with proper directory structure (src/connector, src/normalizer, src/signals, src/storage, src/search, tests/)
  - Create pyproject.toml with dependencies: fastapi, uvicorn, pydantic, hypothesis, pytest, psycopg2-binary, opensearch-py, httpx, python-dotenv
  - Set up virtual environment and install dependencies
  - Configure pytest for unit and property-based testing
  - Create docker-compose.yml for PostgreSQL, OpenSearch, and Metabase
  - Create .env.example file for configuration
  - _Requirements: 1.1, 16.1_

- [ ] 2. Implement database schema and migrations
  - Create SQL migration files for issues, changelogs, comments, sprints, issue_sprint_history, signals, and sync_checkpoints tables
  - Implement database connection module with psycopg2 connection pooling
  - Create migration runner Python script using psycopg2
  - Add indexes for performance (issue_id, project, status, assignee, updated_at, etc.)
  - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

- [ ] 3. Implement JIRA connector authentication and configuration
  - Create ConnectorConfig Pydantic model and configuration loader from environment variables
  - Implement OAuth 2.0 authentication flow using httpx
  - Implement API token authentication as alternative
  - Add secure credential storage using environment variables
  - Create health check method to verify JIRA connectivity
  - _Requirements: 1.1, 16.1, 16.2_

- [ ]* 3.1 Write unit tests for authentication
  - Test successful authentication with valid OAuth tokens
  - Test authentication failure with invalid tokens
  - Test API token authentication
  - _Requirements: 1.1_

- [ ] 4. Implement rate limiting and retry logic
  - Create rate limiter decorator for JIRA API requests using asyncio
  - Implement exponential backoff with jitter for 429 responses
  - Implement retry logic for 5xx errors with max retry count using tenacity library
  - Add timeout handling (30s default) in httpx client
  - Respect Atlassian rate limit headers
  - _Requirements: 5.1, 5.2, 5.3_

- [ ]* 4.1 Write unit tests for rate limiting
  - Test 429 response triggers exponential backoff
  - Test 5xx errors trigger retry logic
  - Test rate limit headers are respected
  - _Requirements: 5.1, 5.2, 5.3_

- [ ] 5. Implement JIRA API client for issue fetching
  - Create JiraClient class with httpx AsyncClient
  - Create async method to fetch single issue with expand=changelog
  - Create async method to search issues with JQL and pagination
  - Implement TLS enforcement for all requests (verify=True in httpx)
  - Add comprehensive error logging with response codes and context using Python logging
  - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 5.4, 16.3_

- [ ]* 5.1 Write property test for issue data completeness
  - **Property 1: Issue data completeness**
  - **Validates: Requirements 1.2, 1.3, 1.4, 1.5, 1.6**

- [ ] 6. Implement normalization layer
  - Create NormalizedIssue Pydantic model and related types (User, ChangelogEntry, Comment, SprintEntry, Version, IssueLink)
  - Implement normalize_issue() function to transform raw JIRA JSON
  - Implement extract_changelog() to parse changelog history
  - Implement extract_comments() to parse comments
  - Implement extract_sprint_history() to parse sprint data from changelog
  - Implement extract_issue_links() to parse issue relationships
  - Handle missing optional fields with defaults using Pydantic Optional fields
  - Add error handling for type conversions and invalid timestamps
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

- [ ]* 6.1 Write property test for normalization field completeness
  - **Property 8: Normalization field completeness**
  - **Validates: Requirements 6.1, 6.2, 6.3, 6.4, 6.5**

- [ ]* 6.2 Write unit tests for normalization edge cases
  - Test missing optional fields handled with defaults
  - Test invalid timestamp formats handled gracefully
  - Test empty changelog arrays processed without errors
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5_

- [ ] 7. Implement analytics store operations
  - Create AnalyticsStore class with psycopg2 connection pool
  - Implement upsert_issue() with ON CONFLICT DO UPDATE on issue_id
  - Implement insert_changelogs() with batch insert using execute_batch and unique constraint handling
  - Implement insert_comments() with batch insert
  - Implement upsert_sprint() with ON CONFLICT DO UPDATE on sprint_id
  - Implement insert_sprint_history() for issue-sprint relationships
  - Implement insert_signals() for computed metrics
  - Add transaction support using context managers
  - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

- [ ]* 7.1 Write property test for idempotent data ingestion
  - **Property 2: Idempotent data ingestion**
  - **Validates: Requirements 2.5, 3.4, 4.3**

- [ ]* 7.2 Write property test for analytics store data completeness
  - **Property 15: Analytics store data completeness**
  - **Validates: Requirements 13.1, 13.2, 13.3, 13.4, 13.5**

- [ ]* 7.3 Write unit tests for storage operations
  - Test duplicate issue upsert updates existing record
  - Test foreign key constraints enforced correctly
  - Test JSONB raw_json field stores and retrieves complex objects
  - Test unique constraint on changelogs prevents duplicates
  - _Requirements: 13.1, 13.2, 13.3, 13.4, 13.5_

- [ ] 8. Implement checkpoint management
  - Create methods to get/set checkpoint timestamp per project
  - Implement checkpoint persistence in sync_checkpoints table
  - Add checkpoint initialization for new projects
  - _Requirements: 2.3, 4.2_

- [ ]* 8.1 Write property test for watermark monotonicity
  - **Property 3: Watermark monotonicity**
  - **Validates: Requirements 2.3, 4.2**

- [ ] 9. Implement backfill functionality
  - Create async backfill_project() method with JQL query construction
  - Implement pagination through search results using startAt parameter
  - Process each page: normalize issues and store in database
  - Update checkpoint after each page
  - Add progress logging using Python logging with tqdm for progress bar
  - Implement batch writes for efficiency
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 5.5_

- [ ]* 9.1 Write unit tests for backfill
  - Test pagination handles multiple pages correctly
  - Test checkpoint updates after each page
  - Test batch writes group records efficiently
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [ ] 10. Implement webhook handler
  - Create POST /webhook endpoint with FastAPI
  - Implement webhook signature validation using HMAC
  - Parse webhook event payload (jira:issue_created, jira:issue_updated, comment_created, comment_updated)
  - Enrich events missing changelog by calling JIRA API asynchronously
  - Normalize and upsert webhook data to database
  - Log webhook delivery status and errors
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 16.4_

- [ ]* 10.1 Write property test for webhook signature validation
  - **Property 4: Webhook signature validation**
  - **Validates: Requirements 3.2, 16.4**

- [ ]* 10.2 Write unit tests for webhook handling
  - Test webhook registration includes all required event types
  - Test webhook events without changelog trigger API enrichment call
  - Test invalid signatures are rejected
  - _Requirements: 3.1, 3.2, 3.3_

- [ ] 11. Implement delta polling
  - Create async delta_poll() method that queries issues with updated >= checkpoint
  - Implement periodic scheduling using asyncio and APScheduler
  - Deduplicate against existing records before upserting
  - Update checkpoint after successful poll
  - _Requirements: 4.1, 4.2, 4.3, 4.4_

- [ ]* 11.1 Write unit tests for delta polling
  - Test JQL query includes checkpoint filter
  - Test checkpoint advances after poll
  - _Requirements: 4.1, 4.2_

- [ ] 12. Implement cycle time signal computation
  - Create CycleTimeComputer class inheriting from SignalComputer ABC
  - Implement SQL query to find first "In Progress" and first resolved transition
  - Calculate duration in hours between transitions using Python datetime
  - Handle unresolved issues (return None)
  - Store computed signals in signals table
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [ ]* 12.1 Write property test for cycle time calculation
  - **Property 9: Cycle time calculation correctness**
  - **Validates: Requirements 7.1, 7.2, 7.3, 7.4**

- [ ]* 12.2 Write unit test for cycle time edge case
  - Test issue with single "In Progress" → "Done" transition computes correct cycle time
  - Test empty changelog returns null cycle time
  - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [ ] 13. Implement blocked time signal computation
  - Create BlockedTimeComputer class inheriting from SignalComputer ABC
  - Implement SQL query to find all blocked periods using LEAD() window function
  - Sum durations of all blocked periods
  - Handle currently blocked issues (use NOW() as end timestamp)
  - Express result in hours
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ]* 13.1 Write property test for blocked time calculation
  - **Property 10: Blocked time calculation correctness**
  - **Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5**

- [ ]* 13.2 Write unit test for blocked time
  - Test issue with multiple blocked periods sums blocked time correctly
  - _Requirements: 8.1, 8.2, 8.3, 8.4_

- [ ] 14. Implement stalled tickets signal computation
  - Create StalledTicketsComputer class inheriting from SignalComputer ABC
  - Implement SQL query to find unresolved issues with no changelog updates for N days
  - Calculate days since last update using EXTRACT(DAY FROM (NOW() - MAX(at)))
  - Include issue_id and days_stalled in output
  - Make N configurable via environment variable (default: 7 days)
  - _Requirements: 9.1, 9.2, 9.3, 9.4_

- [ ]* 14.1 Write property test for stalled ticket identification
  - **Property 11: Stalled ticket identification**
  - **Validates: Requirements 9.1, 9.2, 9.3, 9.4**

- [ ] 15. Implement reopen rate signal computation
  - Create ReopenRateComputer class inheriting from SignalComputer ABC
  - Implement SQL query to count reopened issues (resolved → unresolved transitions)
  - Count total resolved issues in time window
  - Calculate percentage: (reopened / resolved) * 100
  - Filter by time window (window_start, window_end) parameters
  - Handle division by zero using NULLIF() in SQL (return 0)
  - _Requirements: 10.1, 10.2, 10.3, 10.4_

- [ ]* 15.1 Write property test for reopen rate calculation
  - **Property 12: Reopen rate calculation correctness**
  - **Validates: Requirements 10.1, 10.2, 10.3, 10.4**

- [ ]* 15.2 Write unit test for reopen rate edge case
  - Test zero resolved issues returns 0% reopen rate
  - _Requirements: 10.1, 10.2, 10.3_

- [ ] 16. Implement assignee throughput signal computation
  - Create AssigneeThroughputComputer class inheriting from SignalComputer ABC
  - Implement SQL query to count resolved issues per assignee in time window
  - Group by assignee_id and assignee_name using GROUP BY clause
  - Support grouping by sprint or calendar week using DATE_TRUNC()
  - Store assignee identifier, count, and time window in signal record
  - _Requirements: 11.1, 11.2, 11.3, 11.4_

- [ ]* 16.1 Write property test for assignee throughput calculation
  - **Property 13: Assignee throughput calculation correctness**
  - **Validates: Requirements 11.1, 11.2, 11.4**

- [ ]* 16.2 Write unit test for throughput grouping
  - Test grouping by sprint works correctly
  - Test grouping by calendar week works correctly
  - _Requirements: 11.3_

- [ ] 17. Implement untriaged backlog signal computation
  - Create UntriagedBacklogComputer class inheriting from SignalComputer ABC
  - Implement SQL query to find "To Do" issues missing priority, labels, or estimates
  - Count total untriaged issues using COUNT(*)
  - Include issue_id and missing fields in output using CASE statements
  - _Requirements: 12.1, 12.2, 12.3, 12.4_

- [ ]* 17.1 Write property test for untriaged backlog identification
  - **Property 14: Untriaged backlog identification**
  - **Validates: Requirements 12.1, 12.2, 12.3, 12.4**

- [ ] 18. Implement signals engine orchestration
  - Create SignalsEngine class that runs all signal computers
  - Implement async run_all() method to execute all signal computations
  - Add scheduling support for periodic signal computation using APScheduler
  - Implement error handling for individual signal failures with try/except blocks
  - Log signal computation results and errors using Python logging
  - _Requirements: 7.5_

- [ ]* 18.1 Write property test for signal persistence
  - **Property 16: Signal persistence**
  - **Validates: Requirements 7.5**

- [ ] 19. Implement OpenSearch index setup
  - Create SearchIndex class with opensearchpy client
  - Define index mapping with proper field types (keyword, text, date)
  - Create index with mapping on initialization using indices.create()
  - Implement index refresh method
  - _Requirements: 14.1, 14.3, 14.4_

- [ ] 20. Implement OpenSearch indexing operations
  - Implement index_issue() method with upsert semantics using index() with id parameter
  - Implement bulk indexing for batch operations using helpers.bulk()
  - Add error handling for indexing failures with retry queue using Python queue
  - Implement circuit breaker for connection failures using pybreaker library
  - _Requirements: 14.1, 14.2_

- [ ]* 20.1 Write property test for search index data completeness
  - **Property 17: Search index data completeness**
  - **Validates: Requirements 14.1**

- [ ]* 20.2 Write property test for search index upsert idempotency
  - **Property 18: Search index upsert idempotency**
  - **Validates: Requirements 14.2**

- [ ]* 20.3 Write unit test for search index
  - Test issue document indexed with all required fields
  - _Requirements: 14.1_

- [ ] 21. Implement search capabilities
  - Implement full-text search on summary and description fields using match query
  - Implement filtering by project, status, assignee, sprint, labels using term filters
  - Create search query builder for complex queries using bool queries
  - Add pagination support for search results using from and size parameters
  - _Requirements: 14.3, 14.4_

- [ ]* 21.1 Write property test for search capabilities
  - **Property 19: Search capabilities**
  - **Validates: Requirements 14.3, 14.4**

- [ ]* 21.2 Write unit test for search
  - Test full-text search on summary returns relevant results
  - Test filter by status returns only matching issues
  - _Requirements: 14.3, 14.4_

- [ ] 22. Implement dashboard query layer
  - Create DashboardQueries class with methods for each metric
  - Implement get_top_row_metrics() for untriaged count, avg cycle time, blocked hours/week, reopen rate
  - Implement get_per_assignee_metrics() for throughput and stalled tickets
  - Implement get_risk_metrics() for blocked issues and longest-blocked issues
  - Add filter support for sprint and assignee using SQL WHERE clauses
  - Implement query timeout handling with fallback to cached data using Redis or in-memory cache
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5_

- [ ]* 22.1 Write property test for dashboard filter scoping
  - **Property 20: Dashboard filter scoping**
  - **Validates: Requirements 15.4, 15.5**

- [ ]* 22.2 Write unit tests for dashboard queries
  - Test sprint filter scopes metrics to selected sprint
  - Test assignee filter scopes metrics to selected assignee
  - Test top-row metrics query returns expected structure
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5_

- [ ] 23. Create dashboard views in Metabase
  - Connect Metabase to PostgreSQL analytics database
  - Create dashboard with top-row metrics (untriaged, avg cycle time, blocked hours, reopen rate)
  - Create per-assignee metrics view (throughput, stalled tickets)
  - Create risk metrics view (blocked issues, longest-blocked)
  - Add sprint and assignee filter controls
  - Configure auto-refresh for near-real-time updates
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5_

- [ ] 24. Implement connector service API endpoints
  - Create FastAPI app with routers
  - Implement POST /webhook endpoint (already done in task 10)
  - Implement POST /backfill endpoint to trigger manual backfill as background task
  - Implement GET /status endpoint for health check and sync status
  - Implement GET /checkpoint endpoint to view current checkpoint
  - Add request logging middleware using FastAPI middleware
  - Create main.py to run uvicorn server
  - _Requirements: 3.1, 3.5_

- [ ]* 24.1 Write property test for TLS enforcement
  - **Property 6: TLS enforcement**
  - **Validates: Requirements 16.3**

- [ ]* 24.2 Write property test for error logging completeness
  - **Property 7: Error logging completeness**
  - **Validates: Requirements 3.5, 5.4, 16.5**

- [ ] 25. Implement test data generators for property-based tests
  - Create generate_jira_issue() Hypothesis composite strategy with realistic structure
  - Create generate_normalized_issue() for storage tests
  - Create generate_issue_with_status_transitions() for cycle time tests
  - Create generate_issue_with_blocked_periods() for blocked time tests
  - Create generate_user() for user data
  - Create generate_raw_jira_issue() for normalization tests
  - Ensure generators produce valid, constrained data using Hypothesis strategies
  - _Requirements: All testing requirements_

- [ ] 26. Create docker-compose configuration
  - Add PostgreSQL service with persistent volume
  - Add OpenSearch service with persistent volume
  - Add Metabase service connected to PostgreSQL
  - Add connector service with environment variables
  - Configure networking between services
  - Add health checks for all services
  - _Requirements: 1.1_

- [ ] 27. Create demo script and documentation
  - Write demo.py script to run backfill against test JIRA project
  - Add instructions to trigger webhook by creating/updating issue
  - Document how to view computed signals in database using psql
  - Document how to access dashboard (Metabase on http://localhost:3000)
  - Add README.md with setup instructions and architecture diagram
  - Document environment variables and configuration in .env.example
  - _Requirements: All requirements_

- [ ] 28. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ]* 29. Write integration tests
  - Test backfill → normalization → storage → signal computation → dashboard query flow
  - Test webhook → enrichment → normalization → storage → search index flow
  - Test delta poll → deduplication → storage flow
  - _Requirements: All requirements_

- [ ] 30. Final verification and PoC acceptance
  - Verify connector backfills issues + changelogs for test project
  - Verify webhook events appear in analytics with <5s delay
  - Verify all 5+ signals computed and visible in dashboard
  - Verify top 3 stalled/blocked tickets identifiable
  - Verify per-assignee throughput displayed correctly
  - Verify basic error handling and idempotency demonstrated
  - _Requirements: All requirements_
