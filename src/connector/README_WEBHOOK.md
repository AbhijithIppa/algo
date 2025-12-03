# Webhook Handler

The webhook handler module provides functionality for receiving and processing JIRA webhook events in real-time.

## Features

- **Signature Validation**: Validates webhook signatures using HMAC-SHA256 to ensure authenticity
- **Event Parsing**: Parses webhook payloads for supported event types
- **Data Enrichment**: Automatically fetches missing changelog data from JIRA API
- **Normalization**: Transforms raw JIRA data into normalized schema
- **Idempotent Storage**: Stores data with upsert semantics to handle duplicate events

## Supported Event Types

The webhook handler supports the following JIRA webhook events:

- `jira:issue_created` - When a new issue is created
- `jira:issue_updated` - When an issue is updated
- `comment_created` - When a comment is added to an issue
- `comment_updated` - When a comment is updated
- `jira:version_released` - When a version is released (logged but not processed in PoC)

## Usage

### Starting the API Server

```bash
# Using Python directly
python main.py

# Using uvicorn
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
```

### Webhook Endpoint

**POST /webhook**

Receives JIRA webhook events and processes them.

**Headers:**
- `Content-Type: application/json`
- `X-Hub-Signature: <hmac-sha256-signature>` (optional but recommended)

**Request Body:**
```json
{
  "webhookEvent": "jira:issue_updated",
  "timestamp": "2024-01-01T12:00:00Z",
  "issue": {
    "key": "PROJ-123",
    "fields": {
      "summary": "Issue title",
      "status": {"name": "In Progress"},
      ...
    }
  },
  "changelog": {
    "histories": [...]
  }
}
```

**Response (Success):**
```json
{
  "status": "success",
  "event_type": "jira:issue_updated",
  "issue_key": "PROJ-123",
  "message": "Successfully processed webhook for PROJ-123"
}
```

**Response (Invalid Signature):**
```json
{
  "status": "error",
  "error": "signature_validation_failed",
  "message": "Invalid webhook signature"
}
```

### Other Endpoints

**GET /health**

Health check endpoint that verifies JIRA connectivity and database connection.

**GET /status**

Returns connector status and sync information for all configured projects.

**GET /checkpoint/{project}**

Returns the current checkpoint timestamp for a specific project.

## Configuration

The webhook handler requires the following environment variables:

```bash
# JIRA Configuration
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_AUTH_TYPE=api_token
JIRA_API_TOKEN=your_api_token
JIRA_EMAIL=your_email@example.com
JIRA_PROJECTS=PROJ1,PROJ2

# Webhook Configuration
WEBHOOK_SECRET=your_webhook_secret_key

# Database Configuration
DB_HOST=localhost
DB_PORT=5432
DB_NAME=jira_analytics
DB_USER=postgres
DB_PASSWORD=your_password
```

## Registering Webhooks in JIRA

To register webhooks in JIRA:

1. Go to **Settings** → **System** → **WebHooks**
2. Click **Create a WebHook**
3. Configure:
   - **Name**: JIRA Analytics Webhook
   - **Status**: Enabled
   - **URL**: `https://your-domain.com/webhook`
   - **Events**: Select the events you want to receive:
     - Issue: created, updated
     - Comment: created, updated
     - Version: released
4. Save the webhook

## Security

### Signature Validation

The webhook handler validates signatures using HMAC-SHA256:

```python
expected_signature = hmac.new(
    key=webhook_secret.encode('utf-8'),
    msg=payload_bytes,
    digestmod=hashlib.sha256
).hexdigest()
```

If signature validation fails, the webhook returns a 401 Unauthorized response.

### TLS Enforcement

All JIRA API requests use TLS encryption (HTTPS) to protect credentials and data in transit.

## Data Enrichment

Some webhook events (like comment events) don't include changelog data. The webhook handler automatically detects this and fetches the complete issue with changelog from the JIRA API:

```python
if not event.get('has_changelog'):
    full_issue = await jira_client.fetch_issue(
        issue_key=issue_key,
        expand=['changelog']
    )
```

## Error Handling

The webhook handler implements comprehensive error handling:

- **Signature Validation Failures**: Returns 401 Unauthorized
- **Invalid JSON**: Returns 400 Bad Request
- **Unsupported Event Types**: Returns 200 OK with "skipped" status
- **Processing Errors**: Returns 500 Internal Server Error with error details
- **API Enrichment Failures**: Logs error but continues with available data

All errors are logged with detailed context including:
- Event type
- Issue key
- Error type and message
- Request details

## Logging

The webhook handler logs all webhook events and processing steps:

```
INFO - Webhook received: event=jira:issue_updated, issue=PROJ-123, has_signature=True
INFO - Webhook signature validated successfully
INFO - Enriching webhook event for PROJ-123 (missing changelog)
INFO - Successfully enriched event for PROJ-123
INFO - Normalizing issue PROJ-123
INFO - Storing normalized issue PROJ-123
INFO - Webhook processed successfully: event_type=jira:issue_updated, issue_key=PROJ-123
INFO - Webhook delivery status: status=success, event_type=jira:issue_updated, issue_key=PROJ-123
```

## Testing

Run the webhook handler tests:

```bash
# Run webhook handler tests
pytest tests/test_webhook.py -v

# Run API endpoint tests
pytest tests/test_api.py -v

# Run all tests
pytest tests/ -v
```

## Example: Testing Webhooks Locally

You can test webhooks locally using curl:

```bash
# Compute signature
PAYLOAD='{"webhookEvent":"jira:issue_updated","issue":{"key":"TEST-123"}}'
SIGNATURE=$(echo -n "$PAYLOAD" | openssl dgst -sha256 -hmac "your_secret_key" | cut -d' ' -f2)

# Send webhook
curl -X POST http://localhost:8000/webhook \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature: $SIGNATURE" \
  -d "$PAYLOAD"
```

## Requirements

The webhook handler satisfies the following requirements:

- **3.1**: Subscribes to required webhook event types
- **3.2**: Validates webhook signatures
- **3.3**: Enriches events missing changelog data
- **3.4**: Upserts normalized data with idempotency
- **3.5**: Logs delivery status and errors
- **16.4**: Validates event signatures to prevent unauthorized requests
