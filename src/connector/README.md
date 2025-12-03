# JIRA Connector Module

This module provides authentication and configuration management for connecting to JIRA instances.

## Features

- **Configuration Management**: Load and validate configuration from environment variables
- **OAuth 2.0 Authentication**: Support for OAuth 2.0 client credentials flow
- **API Token Authentication**: Support for JIRA API token authentication
- **Health Checks**: Verify connectivity and authentication with JIRA
- **Secure Credential Storage**: Credentials loaded from environment variables

## Components

### `config.py`

Defines configuration models and loaders:

- `Credentials`: Model for authentication credentials
- `ConnectorConfig`: Main configuration model with validation
- `load_config_from_env()`: Load configuration from environment variables

### `auth.py`

Handles authentication with JIRA:

- `JiraAuthenticator`: Main authenticator class
  - `get_auth_headers()`: Get authentication headers for API requests
  - `health_check()`: Verify connectivity to JIRA

### `rate_limiter.py`

Provides rate limiting and retry logic:

- `RateLimiter`: Tracks and enforces rate limits
- `JiraApiClient`: HTTP client with rate limiting and retry logic
- `rate_limited_request()`: Decorator for rate-limited requests
- Handles 429 rate limit responses with exponential backoff
- Retries 5xx server errors with exponential backoff

### `client.py`

High-level JIRA API client:

- `JiraClient`: Main client for JIRA operations
  - `fetch_issue()`: Fetch a single issue with changelog
  - `search_issues()`: Search issues using JQL with pagination
  - `health_check()`: Verify JIRA connectivity
  - Comprehensive error logging with response codes and context
  - TLS enforcement for all requests

## Usage

### Basic Usage with JiraClient

```python
from src.connector import load_config_from_env, JiraClient

# Load configuration
config = load_config_from_env()

# Create client (use as async context manager)
async with JiraClient(config) as client:
    # Fetch a single issue
    issue = await client.fetch_issue('PROJ-123')
    print(f"Issue: {issue['fields']['summary']}")
    
    # Search issues with JQL
    results = await client.search_issues(
        jql='project = PROJ AND status = "In Progress"',
        start_at=0,
        max_results=50
    )
    print(f"Found {results['total']} issues")
    
    # Health check
    health = await client.health_check()
    print(f"Status: {health['status']}")
```

### Low-Level Authentication Usage

```python
from src.connector import load_config_from_env, JiraAuthenticator

# Load configuration
config = load_config_from_env()

# Create authenticator
authenticator = JiraAuthenticator(config)

# Get auth headers for API requests
headers = await authenticator.get_auth_headers()

# Perform health check
health = await authenticator.health_check()
print(f"Status: {health['status']}")
```

### Configuration

Set the following environment variables:

#### Required Variables

- `JIRA_BASE_URL`: Base URL for your JIRA instance (e.g., `https://your-domain.atlassian.net`)
- `JIRA_AUTH_TYPE`: Authentication method (`oauth2` or `api_token`)
- `JIRA_PROJECTS`: Comma-separated list of project keys (e.g., `PROJ1,PROJ2`)
- `WEBHOOK_SECRET`: Secret for webhook signature validation

#### OAuth 2.0 Authentication

- `JIRA_CLIENT_ID`: OAuth 2.0 client ID
- `JIRA_CLIENT_SECRET`: OAuth 2.0 client secret

#### API Token Authentication

- `JIRA_API_TOKEN`: JIRA API token

#### Optional Variables

- `POLL_INTERVAL_MINUTES`: Interval for delta polling (default: 15)
- `BATCH_SIZE`: Number of issues to fetch per page (default: 100)
- `MAX_RETRIES`: Maximum retry attempts (default: 3)
- `REQUEST_TIMEOUT_SECONDS`: HTTP request timeout (default: 30)

### Example .env File

```bash
# JIRA Configuration
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_AUTH_TYPE=api_token
JIRA_API_TOKEN=your_api_token_here
JIRA_PROJECTS=PROJ1,PROJ2

# Webhook Configuration
WEBHOOK_SECRET=your_webhook_secret

# Optional Configuration
POLL_INTERVAL_MINUTES=15
BATCH_SIZE=100
MAX_RETRIES=3
REQUEST_TIMEOUT_SECONDS=30
```

## Authentication Methods

### OAuth 2.0

OAuth 2.0 uses the client credentials flow to obtain access tokens. Tokens are automatically refreshed when they expire.

**Pros:**
- More secure for production environments
- Tokens can be revoked
- Fine-grained permissions

**Cons:**
- More complex setup
- Requires OAuth app configuration in Atlassian

### API Token

API tokens are simpler to set up and use. They're suitable for development and testing.

**Pros:**
- Simple to set up
- Easy to use

**Cons:**
- Less secure than OAuth 2.0
- Cannot be scoped to specific permissions
- Tied to a specific user account

## Security Considerations

1. **Never commit credentials**: Always use environment variables or a secrets manager
2. **Use TLS**: All API requests use TLS encryption (enforced in the authenticator)
3. **Least privilege**: Use JIRA accounts with minimal required permissions
4. **Rotate credentials**: Regularly rotate API tokens and OAuth secrets
5. **Secure storage**: Store credentials in secure environment variables or secrets managers

## Testing

Run the unit tests:

```bash
pytest tests/test_connector_config.py tests/test_connector_auth.py tests/test_connector_client.py -v
```

Run the demo scripts:

```bash
# Authentication demo
python examples/connector_demo.py

# Client demo (fetch and search issues)
python examples/client_demo.py

# Rate limiter demo
python examples/rate_limiter_demo.py
```

## Requirements Validation

This implementation satisfies the following requirements:

- **Requirement 1.1**: Authenticates with JIRA using OAuth 2.0 or API tokens
- **Requirement 1.2**: Fetches core fields (issue key, type, summary, description, status, created, updated, resolution, priority, labels, components)
- **Requirement 1.3**: Fetches user fields (reporter, assignee, watchers)
- **Requirement 1.4**: Expands changelog to retrieve full history
- **Requirement 1.5**: Includes comments with body, author, and created timestamp
- **Requirement 1.6**: Includes sprint history and issue links
- **Requirement 5.1**: Handles 429 rate limit responses with exponential backoff and jitter
- **Requirement 5.2**: Retries 5xx server errors with exponential backoff
- **Requirement 5.3**: Respects Atlassian rate limit headers
- **Requirement 5.4**: Comprehensive error logging with response codes and context
- **Requirement 16.1**: Credentials stored securely in environment variables
- **Requirement 16.2**: Supports least-privilege JIRA accounts
- **Requirement 16.3**: Uses TLS for all API requests (verify=True in httpx)

## Error Handling

The module provides comprehensive error handling:

- **Configuration errors**: Raised when required environment variables are missing
- **Validation errors**: Raised when configuration values are invalid
- **Authentication errors**: Raised when credentials are invalid or missing
- **Network errors**: Caught and reported in health checks

## Future Enhancements

Potential improvements for production use:

1. Support for refresh token flow in OAuth 2.0
2. Integration with secrets managers (AWS Secrets Manager, HashiCorp Vault)
3. Support for JIRA Server (on-premise) authentication
4. Credential rotation automation
5. Enhanced logging and monitoring
