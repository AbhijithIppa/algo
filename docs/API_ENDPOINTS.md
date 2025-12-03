# JIRA Analytics API Endpoints

## Overview

The JIRA Analytics PoC API provides endpoints for webhook handling, backfill operations, and status monitoring.

## Base URL

```
http://localhost:8000
```

## Endpoints

### Health & Status

#### GET /
Root endpoint returning service information.

**Response:**
```json
{
  "service": "JIRA Analytics PoC",
  "version": "1.0.0",
  "status": "running"
}
```

#### GET /health
Health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "jira_connection": "connected",
  "database": "connected"
}
```

#### GET /status
Get connector status and sync information for all projects.

**Response:**
```json
{
  "status": "running",
  "configured_projects": ["PROJ1", "PROJ2"],
  "projects_status": [
    {
      "project": "PROJ1",
      "last_updated_at": "2024-01-15T10:30:00",
      "last_sync_at": "2024-01-15T10:35:00",
      "sync_type": "backfill"
    }
  ],
  "supported_webhook_events": [
    "jira:issue_created",
    "jira:issue_updated",
    "comment_created",
    "comment_updated"
  ]
}
```

#### GET /checkpoint/{project}
Get checkpoint timestamp for a specific project.

**Parameters:**
- `project` (path): Project key (e.g., "PROJ1")

**Response:**
```json
{
  "project": "PROJ1",
  "last_updated_at": "2024-01-15T10:30:00",
  "exists": true
}
```

### Webhook

#### POST /webhook
Receive JIRA webhook events.

**Headers:**
- `X-Hub-Signature` (optional): Webhook signature for validation

**Request Body:**
```json
{
  "webhookEvent": "jira:issue_updated",
  "issue": {
    "key": "PROJ-123",
    "fields": { ... }
  },
  "changelog": { ... }
}
```

**Response:**
```json
{
  "status": "success",
  "event_type": "jira:issue_updated",
  "issue_key": "PROJ-123",
  "message": "Webhook processed successfully"
}
```

### Backfill

#### POST /backfill
Trigger manual backfill operation as a background task.

**Request Body:**
```json
{
  "project": "PROJ1",
  "jql_filter": "status = Done",
  "start_at": 0
}
```

**Parameters:**
- `project` (optional): Specific project to backfill. If omitted, backfills all configured projects.
- `jql_filter` (optional): Additional JQL filter to apply
- `start_at` (optional): Starting index for pagination (default: 0)

**Response:**
```json
{
  "status": "queued",
  "task_id": "backfill_20240115_103000_a1b2c3d4",
  "project": "PROJ1",
  "message": "Backfill task queued successfully",
  "status_url": "/backfill/status/backfill_20240115_103000_a1b2c3d4"
}
```

#### GET /backfill/status/{task_id}
Get status of a backfill task.

**Parameters:**
- `task_id` (path): Task identifier returned from POST /backfill

**Response (Queued):**
```json
{
  "status": "queued",
  "project": "PROJ1",
  "queued_at": "2024-01-15T10:30:00"
}
```

**Response (Running):**
```json
{
  "status": "running",
  "project": "PROJ1",
  "started_at": "2024-01-15T10:30:05",
  "progress": null,
  "error": null
}
```

**Response (Completed):**
```json
{
  "status": "completed",
  "project": "PROJ1",
  "started_at": "2024-01-15T10:30:05",
  "completed_at": "2024-01-15T10:35:20",
  "result": {
    "total_issues": 150,
    "processed_issues": 150,
    "pages_processed": 3,
    "latest_checkpoint": "2024-01-15T09:45:00",
    "errors": []
  },
  "error": null
}
```

**Response (Failed):**
```json
{
  "status": "failed",
  "project": "PROJ1",
  "started_at": "2024-01-15T10:30:05",
  "failed_at": "2024-01-15T10:32:15",
  "error": "Connection timeout"
}
```

## Usage Examples

### Start the API Server

```bash
# Using main.py
python main.py

# Or using uvicorn directly
uvicorn src.api.app:app --reload --host 0.0.0.0 --port 8000
```

### Trigger Backfill for Specific Project

```bash
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{
    "project": "PROJ1",
    "start_at": 0
  }'
```

### Trigger Backfill for All Projects

```bash
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{}'
```

### Check Backfill Status

```bash
curl http://localhost:8000/backfill/status/backfill_20240115_103000_a1b2c3d4
```

### Check Connector Status

```bash
curl http://localhost:8000/status
```

### Check Project Checkpoint

```bash
curl http://localhost:8000/checkpoint/PROJ1
```

## Requirements Validation

This implementation satisfies the following requirements:

- **Requirement 3.1**: POST /webhook endpoint receives JIRA webhook events
- **Requirement 3.5**: Request logging middleware logs all API requests and responses
- **POST /backfill endpoint**: Triggers manual backfill as background task
- **GET /status endpoint**: Returns comprehensive sync status
- **GET /checkpoint endpoint**: Returns checkpoint information
- **main.py**: Runs uvicorn server

## Notes

- The backfill operation runs as a background task, allowing the API to remain responsive
- Task status is tracked in memory and can be queried using the task ID
- All endpoints include comprehensive error handling and logging
- Request logging middleware is automatically applied to all endpoints
