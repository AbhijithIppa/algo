# JIRA Analytics PoC - Quick Reference

## Quick Start Commands

```bash
# Setup
cp .env.example .env          # Configure environment
docker-compose up -d          # Start services
python -m src.storage.migrations migrate  # Run migrations

# Demo
python demo.py                # Full demo
python demo.py --quick        # Quick demo (no backfill/signals)

# API Server
python main.py                # Start API server
```

## Common Commands

### Data Ingestion

```bash
# Backfill
python demo.py --project YOUR_PROJECT_KEY
curl -X POST http://localhost:8000/backfill -H "Content-Type: application/json" -d '{"project_key": "YOUR_PROJECT_KEY"}'

# Delta Poll
curl -X POST http://localhost:8000/delta-poll

# Webhook (configure in JIRA)
# URL: http://your-server:8000/webhook
# Events: jira:issue_created, jira:issue_updated, comment_created, comment_updated
```

### Signal Computation

```bash
# Compute all signals
curl -X POST http://localhost:8000/compute-signals

# Compute for specific project
curl -X POST http://localhost:8000/compute-signals -H "Content-Type: application/json" -d '{"project_key": "YOUR_PROJECT_KEY"}'
```

### Database Queries

```bash
# Connect
psql -h localhost -U analytics_user -d jira_analytics

# Recent issues
SELECT issue_id, status, summary, updated_at FROM issues ORDER BY updated_at DESC LIMIT 10;

# Cycle time
SELECT i.issue_id, i.summary, s.value AS cycle_hours FROM signals s JOIN issues i ON s.issue_id = i.issue_id WHERE s.signal_name = 'cycle_time' ORDER BY s.value DESC LIMIT 10;

# Stalled tickets
SELECT i.issue_id, i.summary, EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled FROM issues i LEFT JOIN changelogs c ON i.issue_id = c.issue_id WHERE i.resolution IS NULL GROUP BY i.issue_id, i.summary HAVING MAX(c.at) < NOW() - INTERVAL '7 days' ORDER BY days_stalled DESC;

# Assignee throughput
SELECT i.assignee_name, COUNT(*) AS resolved_count FROM issues i JOIN changelogs c ON i.issue_id = c.issue_id WHERE c.field = 'status' AND c.to_val IN ('Done', 'Resolved', 'Closed') AND c.at >= NOW() - INTERVAL '14 days' GROUP BY i.assignee_name ORDER BY resolved_count DESC;
```

### Service Management

```bash
# Start all services
docker-compose up -d

# Stop all services
docker-compose down

# View logs
docker-compose logs -f
docker-compose logs -f connector
docker-compose logs -f postgres

# Restart service
docker-compose restart connector

# Check status
docker-compose ps
```

### Testing

```bash
# All tests
pytest tests/

# Unit tests only
pytest tests/ -m unit

# Property tests only
pytest tests/ -m property

# Specific test file
pytest tests/test_normalizer.py -v

# With coverage
pytest tests/ --cov=src --cov-report=html
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/status` | System health and sync status |
| GET | `/checkpoint/{project}` | Last sync checkpoint |
| POST | `/backfill` | Trigger backfill |
| POST | `/webhook` | Receive JIRA webhooks |
| POST | `/delta-poll` | Trigger delta poll |
| POST | `/compute-signals` | Compute signals |
| GET | `/search` | Search issues |

## Environment Variables

### Required

```bash
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_AUTH_TYPE=api_token
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your_api_token
JIRA_PROJECTS=PROJECT1,PROJECT2
WEBHOOK_SECRET=your_webhook_secret
```

### Optional (with defaults)

```bash
POLL_INTERVAL_MINUTES=15
BATCH_SIZE=100
MAX_RETRIES=3
REQUEST_TIMEOUT_SECONDS=30
STALLED_DAYS_THRESHOLD=7
LOG_LEVEL=INFO
```

## Database Schema

### Tables

- `issues` - JIRA issues with core fields
- `changelogs` - Issue change history
- `comments` - Issue comments
- `sprints` - Sprint information
- `issue_sprint_history` - Issue-sprint relationships
- `signals` - Computed metrics
- `sync_checkpoints` - Sync state tracking

### Key Columns

**issues:**
- `issue_id` (PK) - JIRA issue key
- `project` - Project key
- `status` - Current status
- `assignee_id`, `assignee_name` - Assignee info
- `created_at`, `updated_at` - Timestamps
- `raw_json` - Original JIRA response

**changelogs:**
- `issue_id` (FK) - Related issue
- `at` - Change timestamp
- `field` - Changed field name
- `from_val`, `to_val` - Old and new values
- `by_user_id`, `by_user_name` - User who made change

**signals:**
- `issue_id` (FK) - Related issue (null for aggregates)
- `signal_name` - Signal type
- `value` - Computed value
- `window_start`, `window_end` - Time window
- `computed_at` - Computation timestamp

## Signals

| Signal | Description | Unit |
|--------|-------------|------|
| `cycle_time` | Time from "In Progress" to resolution | Hours |
| `blocked_time` | Total time in "Blocked" status | Hours |
| `stalled_tickets` | Issues with no updates for N days | Count |
| `reopen_rate` | % of resolved issues reopened | Percentage |
| `assignee_throughput` | Issues resolved per assignee | Count |
| `untriaged_backlog` | Issues missing priority/labels | Count |

## Dashboard Metrics

### Top Row
- Untriaged issue count
- Average cycle time (last 30 days)
- Blocked hours per week
- Reopen rate percentage

### Per-Assignee
- Throughput (resolved in last 14 days)
- Stalled ticket count (no updates for 7+ days)

### Risk Indicators
- Issues blocked by unresolved blockers
- Top 10 longest-blocked issues

## Troubleshooting

### Database Connection Failed
```bash
docker-compose up -d postgres
psql -h localhost -U analytics_user -d jira_analytics
```

### Migrations Not Applied
```bash
python -m src.storage.migrations status
python -m src.storage.migrations migrate
```

### Authentication Failed
```bash
# Check credentials in .env
# Test: python examples/connector_demo.py
# Generate new token: https://id.atlassian.com/manage-profile/security/api-tokens
```

### Webhooks Not Working
```bash
# Check API server is running
# Check webhook URL is accessible
# Check webhook secret matches .env
# Use ngrok for local testing: ngrok http 8000
```

### No Signals Computed
```bash
# Check data exists
psql -h localhost -U analytics_user -d jira_analytics -c "SELECT COUNT(*) FROM changelogs;"

# Manually trigger
curl -X POST http://localhost:8000/compute-signals
```

## File Locations

```
.
├── demo.py                    # Interactive demo script
├── main.py                    # API server entry point
├── .env                       # Configuration (create from .env.example)
├── docker-compose.yml         # Infrastructure setup
├── pyproject.toml            # Python dependencies
│
├── src/
│   ├── connector/            # JIRA API client
│   ├── normalizer/           # Data transformation
│   ├── signals/              # Signal computation
│   ├── storage/              # Database operations
│   ├── search/               # OpenSearch indexing
│   └── api/                  # REST API
│
├── tests/                    # Unit and property tests
├── examples/                 # Example scripts
│
└── docs/
    ├── USAGE.md              # Detailed usage guide
    ├── METABASE_SETUP.md     # Dashboard setup
    ├── API_ENDPOINTS.md      # API documentation
    └── QUICK_REFERENCE.md    # This file
```

## Useful Links

- **Metabase:** http://localhost:3000
- **API Docs:** http://localhost:8000/docs (when server is running)
- **PostgreSQL:** localhost:5432
- **OpenSearch:** localhost:9200

## Support

For issues not covered here:

1. Check logs: `docker-compose logs -f`
2. Enable debug: `LOG_LEVEL=DEBUG` in `.env`
3. Run demo: `python demo.py 2>&1 | tee demo.log`
4. See: `docs/USAGE.md` and `README.md`
