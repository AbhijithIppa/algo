# JIRA Analytics PoC

A proof-of-concept system that ingests data from JIRA projects, computes actionable engineering signals, and surfaces insights through a lightweight analytics store and dashboard.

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

## Project Structure

```
.
├── src/
│   ├── connector/      # JIRA API client and webhook handler
│   ├── normalizer/     # Data transformation layer
│   ├── signals/        # Signal computation engine
│   ├── storage/        # PostgreSQL operations
│   └── search/         # OpenSearch indexing
├── tests/              # Unit and property-based tests
├── docker-compose.yml  # Infrastructure setup
├── pyproject.toml      # Python dependencies
└── .env.example        # Configuration template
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
docker-compose up -d postgres opensearch metabase
```

5. Run database migrations:
```bash
# Option 1: Use the setup script (recommended)
./scripts/setup_database.sh

# Option 2: Run migrations directly
python -m src.storage.migrations migrate

# Check migration status
python -m src.storage.migrations status
```

6. Start the connector service:
```bash
# Option 1: Run locally
uvicorn src.connector.main:app --reload

# Option 2: Run in Docker
docker-compose --profile full up -d
```

## Usage

### Initial Backfill

Trigger a backfill for a specific project:
```bash
curl -X POST http://localhost:8000/backfill \
  -H "Content-Type: application/json" \
  -d '{"project_key": "PROJECT1"}'
```

### Webhook Setup

1. In JIRA, go to Settings → System → Webhooks
2. Create a new webhook with URL: `http://your-server:8000/webhook`
3. Select events: `jira:issue_created`, `jira:issue_updated`, `comment_created`, `comment_updated`
4. Set the webhook secret in your `.env` file

### Dashboard Access

Access Metabase at http://localhost:3000 and connect to the PostgreSQL database:
- Host: `postgres`
- Port: `5432`
- Database: `jira_analytics`
- Username: `analytics_user`
- Password: `analytics_pass`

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

## Configuration

See `.env.example` for all available configuration options.

Key settings:
- `JIRA_BASE_URL`: Your JIRA instance URL
- `JIRA_AUTH_TYPE`: Authentication method (`oauth2` or `api_token`)
- `POLL_INTERVAL_MINUTES`: Frequency of delta polling (default: 15)
- `STALLED_DAYS_THRESHOLD`: Days before an issue is considered stalled (default: 7)

## Development

### Adding New Signals

1. Create a new signal computer class in `src/signals/`
2. Inherit from `SignalComputer` ABC
3. Implement `name` property and `compute()` method
4. Register the signal in `SignalsEngine`

### Running Tests

The project uses pytest with Hypothesis for property-based testing. Each property test runs 100+ iterations to verify correctness across a wide range of inputs.

## License

MIT
