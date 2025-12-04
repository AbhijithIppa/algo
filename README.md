# JIRA Analytics PoC

A proof-of-concept system that ingests data from JIRA projects, computes actionable engineering signals, and surfaces insights through a lightweight analytics store and dashboard.

**🚀 New here? Start with the [Getting Started Guide](GETTING_STARTED.md) - get up and running in 10 minutes!**

## Architecture

The system follows a microservices-based data pipeline:

```
JIRA API/Webhooks → Connector → Normalization → Signals Engine → Data Sinks (PostgreSQL + OpenSearch) → Dashboard
```

## Features

- **Data Ingestion**: Initial backfill, webhook events, and incremental delta polling
- **Signal Computation**: Cycle time, blocked time, stalled tickets, reopen rate, throughput, untriaged backlog
- **Search**: Full-text search and filtering via OpenSearch
- **Dashboard**: Metabase-based visualization of KPIs and metrics

## Documentation

- **[Quick Reference](docs/QUICK_REFERENCE.md)** - Command cheat sheet and quick reference
- **[Usage Guide](docs/USAGE.md)** - Detailed usage instructions and workflows
- **[Metabase Setup](docs/METABASE_SETUP.md)** - Dashboard configuration guide
- **[Metabase Troubleshooting](docs/METABASE_TROUBLESHOOTING.md)** - Common Metabase issues and solutions
- **[API Endpoints](docs/API_ENDPOINTS.md)** - REST API documentation
- **Component READMEs:**
  - [Connector](src/connector/README.md) - JIRA API client details
  - [Storage](src/storage/README.md) - Database schema and operations
  - [Search](src/search/README.md) - OpenSearch indexing

## Project Structure

```
.
├── demo.py             # Interactive demo script
├── main.py             # API server entry point
├── .env.example        # Configuration template
├── docker-compose.yml  # Infrastructure setup
├── pyproject.toml      # Python dependencies
│
├── src/
│   ├── connector/      # JIRA API client and webhook handler
│   ├── normalizer/     # Data transformation layer
│   ├── signals/        # Signal computation engine
│   ├── storage/        # PostgreSQL operations
│   ├── search/         # OpenSearch indexing
│   └── api/            # REST API endpoints
│
├── tests/              # Unit and property-based tests
├── examples/           # Example scripts
│
└── docs/
    ├── USAGE.md              # Detailed usage guide
    ├── QUICK_REFERENCE.md    # Command cheat sheet
    ├── METABASE_SETUP.md     # Dashboard setup
    └── API_ENDPOINTS.md      # API documentation
```

## Setup

### Prerequisites

- Python 3.9+
- Docker and Docker Compose
- JIRA account with API access

### Installation

1. Clone the repository and navigate to the project directory

2. Create a virtual environment and install dependencies:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -e .
```

3. Copy `.env.example` to `.env` and configure your JIRA credentials:
```bash
cp .env.example .env
# Edit .env with your JIRA configuration
```

4. Start the infrastructure services:
```bash
docker-compose up -d postgres opensearch
```

5. Create the Metabase database:
```bash
# Wait for PostgreSQL to be ready (about 10 seconds)
sleep 10

# Create metabase database
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "CREATE DATABASE metabase;"
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;"

# Or use the setup script
./scripts/setup_metabase_db.sh
```

6. Start Metabase:
```bash
docker-compose up -d metabase
```

7. Run database migrations:
```bash
# Option 1: Use the setup script (recommended)
./scripts/setup_database.sh

# Option 2: Run migrations directly
python -m src.storage.migrations migrate

# Check migration status
python -m src.storage.migrations status
```

8. Start the connector service:
```bash
# Option 1: Run locally
uvicorn src.connector.main:app --reload

# Option 2: Run in Docker
docker-compose --profile full up -d
```

## Quick Start

### Run the Interactive Demo

The easiest way to get started is to run the interactive demo script:

```bash
# Run the full demo (includes backfill and signal computation)
python demo.py

# Run a quick demo (skips backfill and signals)
python demo.py --quick

# Run demo for a specific project
python demo.py --project YOUR_PROJECT_KEY
```

The demo script will:
1. Verify prerequisites (database, configuration)
2. Perform initial backfill of JIRA data
3. Compute engineering signals
4. Verify data in the database
5. Provide instructions for webhook setup and dashboard access

## Usage

### Initial Backfill

**Option 1: Using the demo script (recommended)**
```bash
python demo.py --project YOUR_PROJECT_KEY
```

**Option 2: Using the API endpoint**
```bash
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{"project_key": "PROJECT1"}'
```

**Option 3: Using the example script**
```bash
python examples/backfill_demo.py
```

### Webhook Setup

1. **Start the API server**
   ```bash
   python main.py
   # or
   uvicorn src.api.app:app --reload
   ```

2. **Configure webhook in JIRA**
   - Go to: Settings → System → Webhooks
   - Click "Create a Webhook"
   - Configure:
     - Name: `JIRA Analytics PoC`
     - URL: `http://your-server:8000/webhook`
     - Events: Select these events:
       - `jira:issue_created`
       - `jira:issue_updated`
       - `comment_created`
       - `comment_updated`
     - Secret: Use the value from your `.env` file (`WEBHOOK_SECRET`)

3. **Test the webhook**
   - Create or update an issue in JIRA
   - Check the API server logs for webhook events
   - Verify data appears in the database (see "Viewing Data" section below)

### Delta Polling

The system automatically performs incremental polling to catch any missed webhook events. Configure the polling interval in `.env`:

```bash
POLL_INTERVAL_MINUTES=15  # Poll every 15 minutes
```

To manually trigger a delta poll:
```bash
curl -X POST http://localhost:8000/delta-poll
```

### Dashboard Setup

1. **Verify Setup**
   ```bash
   python scripts/setup_metabase.py
   ```
   This will check connectivity and export pre-built queries.

2. **Quick Start** (5 minutes)
   - Follow the [Quick Start Guide](docs/METABASE_QUICK_START.md)
   - Access Metabase at http://localhost:3000
   - Use pre-built queries from `metabase_queries.json`

3. **Detailed Setup**
   - See [Complete Metabase Setup Guide](docs/METABASE_SETUP.md)
   - Includes all dashboard questions and configuration

**Connection Details:**

**If Metabase is running in Docker (recommended):**
- Database type: `PostgreSQL`
- Host: `postgres` (Docker network hostname)
- Port: `5432`
- Database name: `jira_analytics`
- Username: `analytics_user`
- Password: `analytics_pass`

**If Metabase is running locally (outside Docker):**
- Database type: `PostgreSQL`
- Host: `localhost`
- Port: `5432`
- Database name: `jira_analytics`
- Username: `analytics_user`
- Password: `analytics_pass`

**Note:** Since you're running Metabase via docker-compose, use `postgres` as the host, NOT `localhost`.

**Dashboard Features:**
- Top-row metrics: Untriaged count, avg cycle time, blocked hours/week, reopen rate
- Per-assignee metrics: Throughput, stalled tickets
- Risk indicators: Blocked issues, longest-blocked issues
- Filters: Project, Sprint, Assignee
- Auto-refresh: Configurable (recommended: 5 minutes)

## Viewing Data

### Using psql

Connect to the database:
```bash
psql -h localhost -U analytics_user -d jira_analytics
# Password: analytics_pass
```

**View recent issues:**
```sql
SELECT issue_id, type, status, summary, updated_at
FROM issues
ORDER BY updated_at DESC
LIMIT 10;
```

**View computed signals:**
```sql
-- Cycle time
SELECT i.issue_id, i.summary, s.value AS cycle_hours
FROM signals s
JOIN issues i ON s.issue_id = i.issue_id
WHERE s.signal_name = 'cycle_time'
ORDER BY s.value DESC
LIMIT 10;

-- Blocked time
SELECT i.issue_id, i.summary, s.value AS blocked_hours
FROM signals s
JOIN issues i ON s.issue_id = i.issue_id
WHERE s.signal_name = 'blocked_time'
  AND s.value > 0
ORDER BY s.value DESC;

-- Stalled tickets
SELECT i.issue_id, i.summary, i.status, i.assignee_name,
       EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled
FROM issues i
LEFT JOIN changelogs c ON i.issue_id = c.issue_id
WHERE i.resolution IS NULL
GROUP BY i.issue_id, i.summary, i.status, i.assignee_name
HAVING MAX(c.at) < NOW() - INTERVAL '7 days'
ORDER BY days_stalled DESC;
```

**View status transitions:**
```sql
SELECT c.issue_id, c.at, c.from_val, c.to_val, c.by_user_name
FROM changelogs c
WHERE c.field = 'status'
  AND c.issue_id = 'PROJECT-123'  -- Replace with your issue key
ORDER BY c.at;
```

For more query examples, run:
```bash
python demo.py --quick
```

### Using the API

**Check sync status:**
```bash
curl http://localhost:8000/status
```

**Get checkpoint for a project:**
```bash
curl http://localhost:8000/checkpoint/PROJECT1
```

**Trigger signal computation:**
```bash
curl -X POST http://localhost:8000/compute-signals
```

## Testing

Run unit tests:
```bash
pytest tests/ -m unit
```

Run property-based tests:
```bash
pytest tests/ -m property
```

Run all tests with coverage:
```bash
pytest tests/ --cov=src --cov-report=html
```

Run specific test file:
```bash
pytest tests/test_normalizer.py -v
```

## Configuration

See `.env.example` for all available configuration options.

### Required Environment Variables

**JIRA Configuration:**
- `JIRA_BASE_URL`: Your JIRA instance URL (e.g., `https://your-domain.atlassian.net`)
- `JIRA_AUTH_TYPE`: Authentication method (`oauth2` or `api_token`)
- `JIRA_PROJECTS`: Comma-separated list of project keys (e.g., `PROJECT1,PROJECT2`)

**For API Token Authentication:**
- `JIRA_EMAIL`: Your JIRA email address
- `JIRA_API_TOKEN`: API token from JIRA (generate at: https://id.atlassian.com/manage-profile/security/api-tokens)

**For OAuth2 Authentication:**
- `JIRA_CLIENT_ID`: OAuth2 client ID
- `JIRA_CLIENT_SECRET`: OAuth2 client secret

**Webhook Configuration:**
- `WEBHOOK_SECRET`: Secret key for webhook signature validation (generate a random string)

### Optional Configuration

**Connector Settings:**
- `POLL_INTERVAL_MINUTES`: Frequency of delta polling (default: `15`)
- `BATCH_SIZE`: Number of issues to fetch per page (default: `100`)
- `MAX_RETRIES`: Maximum retry attempts for failed requests (default: `3`)
- `REQUEST_TIMEOUT_SECONDS`: Timeout for API requests (default: `30`)

**Database Settings:**
- `DB_HOST`: PostgreSQL host (default: `localhost`)
- `DB_PORT`: PostgreSQL port (default: `5432`)
- `DB_NAME`: Database name (default: `jira_analytics`)
- `DB_USER`: Database user (default: `analytics_user`)
- `DB_PASSWORD`: Database password (default: `analytics_pass`)

**OpenSearch Settings:**
- `OPENSEARCH_HOST`: OpenSearch host (default: `localhost`)
- `OPENSEARCH_PORT`: OpenSearch port (default: `9200`)
- `OPENSEARCH_INDEX_NAME`: Index name (default: `jira_issues`)

**Signal Computation:**
- `STALLED_DAYS_THRESHOLD`: Days before an issue is considered stalled (default: `7`)
- `SIGNAL_COMPUTATION_SCHEDULE`: Cron expression for scheduled signal computation (default: `0 */6 * * *` - every 6 hours)

**Logging:**
- `LOG_LEVEL`: Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) (default: `INFO`)
- `LOG_FORMAT`: Log format (`json` or `text`) (default: `json`)

## Development

### Adding New Signals

1. Create a new signal computer class in `src/signals/`
2. Inherit from `SignalComputer` ABC
3. Implement `name` property and `compute()` method
4. Register the signal in `SignalsEngine`

### Running Tests

The project uses pytest with Hypothesis for property-based testing. Each property test runs 100+ iterations to verify correctness across a wide range of inputs.

## Troubleshooting

### Database Connection Issues

**Problem:** `psycopg2.OperationalError: could not connect to server`

**Solution:**
1. Ensure PostgreSQL is running: `docker-compose ps postgres`
2. Start if not running: `docker-compose up -d postgres`
3. Check connection: `psql -h localhost -U analytics_user -d jira_analytics`

### Migration Issues

**Problem:** Tables don't exist or migrations fail

**Solution:**
```bash
# Check migration status
python -m src.storage.migrations status

# Run migrations
python -m src.storage.migrations migrate

# If migrations are stuck, reset (WARNING: deletes all data)
python -m src.storage.migrations reset
python -m src.storage.migrations migrate
```

### JIRA Authentication Issues

**Problem:** `401 Unauthorized` or authentication failures

**Solution:**
1. Verify your credentials in `.env`
2. For API token auth:
   - Ensure `JIRA_EMAIL` matches your JIRA account
   - Generate a new API token at: https://id.atlassian.com/manage-profile/security/api-tokens
3. Test authentication: `python examples/connector_demo.py`

### Webhook Not Receiving Events

**Problem:** Webhooks configured but no events received

**Solution:**
1. Ensure API server is running: `python main.py`
2. Check webhook configuration in JIRA:
   - URL should be accessible from JIRA (use ngrok for local testing)
   - Events should be selected: `jira:issue_created`, `jira:issue_updated`, etc.
   - Secret should match `WEBHOOK_SECRET` in `.env`
3. Check API server logs for webhook events
4. Test webhook signature validation: `python examples/webhook_demo.py`

### Signal Computation Issues

**Problem:** Signals not computed or showing null values

**Solution:**
1. Ensure data is backfilled: `python demo.py --skip-signals`
2. Check for changelog data: `SELECT COUNT(*) FROM changelogs;`
3. Manually trigger signal computation: `curl -X POST http://localhost:8000/compute-signals`
4. Check logs for errors: `docker-compose logs connector`

### Metabase Connection Issues

**Problem:** Cannot connect Metabase to PostgreSQL

**Solution:**
1. If Metabase is running in Docker, use host: `postgres` (not `localhost`)
2. If Metabase is running locally, use host: `localhost`
3. Verify database credentials match `.env` configuration
4. Test connection: `psql -h localhost -U analytics_user -d jira_analytics`

### Performance Issues

**Problem:** Backfill or queries are slow

**Solution:**
1. Reduce batch size: Set `BATCH_SIZE=50` in `.env`
2. Increase rate limit tolerance: Set `MAX_RETRIES=5` in `.env`
3. Check database indexes: `python scripts/verify_schema.py`
4. Monitor resource usage: `docker stats`

### Getting Help

If you encounter issues not covered here:

1. Check the logs:
   ```bash
   # API server logs
   docker-compose logs connector
   
   # Database logs
   docker-compose logs postgres
   
   # All services
   docker-compose logs
   ```

2. Enable debug logging:
   ```bash
   # In .env
   LOG_LEVEL=DEBUG
   ```

3. Run the demo script with verbose output:
   ```bash
   python demo.py --project YOUR_PROJECT_KEY 2>&1 | tee demo.log
   ```

4. Check the documentation:
   - `docs/API_ENDPOINTS.md`: API documentation
   - `docs/METABASE_SETUP.md`: Dashboard setup
   - `src/connector/README.md`: Connector details
   - `src/storage/README.md`: Storage layer details

## Architecture Diagram

```mermaid
graph TB
    subgraph "Data Sources"
        A[JIRA API]
        B[JIRA Webhooks]
    end
    
    subgraph "Ingestion Layer"
        C[JIRA Connector]
        D[Rate Limiter]
        E[Backfill Service]
        F[Webhook Handler]
        G[Delta Poll Service]
    end
    
    subgraph "Processing Layer"
        H[Normalization Layer]
        I[Signals Engine]
    end
    
    subgraph "Storage Layer"
        J[(PostgreSQL)]
        K[(OpenSearch)]
    end
    
    subgraph "Presentation Layer"
        L[REST API]
        M[Metabase Dashboard]
    end
    
    A -->|REST API| C
    B -->|HTTP POST| F
    C --> D
    D --> E
    D --> F
    D --> G
    E --> H
    F --> H
    G --> H
    H --> J
    H --> K
    J --> I
    I --> J
    J --> L
    K --> L
    J --> M
    
    style A fill:#e1f5ff
    style B fill:#e1f5ff
    style C fill:#fff4e1
    style H fill:#ffe1f5
    style I fill:#ffe1f5
    style J fill:#e1ffe1
    style K fill:#e1ffe1
    style M fill:#f5e1ff
```

## License

MIT
