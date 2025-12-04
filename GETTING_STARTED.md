# Getting Started with JIRA Analytics PoC

Welcome! This guide will help you get the JIRA Analytics PoC up and running in under 10 minutes.

## Prerequisites

Before you begin, ensure you have:

- ✅ **Docker & Docker Compose** - [Install Docker](https://docs.docker.com/get-docker/)
- ✅ **Python 3.9+** - [Install Python](https://www.python.org/downloads/)
- ✅ **JIRA Account** - With API access to your projects
- ✅ **10 minutes** - That's all you need!

## Step 1: Clone and Setup (2 minutes)

```bash
# Navigate to the project directory
cd jira-analytics-poc

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e .
```

## Step 2: Configure Environment (3 minutes)

```bash
# Copy the example configuration
cp .env.example .env

# Edit .env with your favorite editor
nano .env  # or vim, code, etc.
```

**Minimum required configuration:**

```bash
# Your JIRA instance URL
JIRA_BASE_URL=https://your-company.atlassian.net

# Authentication (use API token - it's easier!)
JIRA_AUTH_TYPE=api_token
JIRA_EMAIL=your-email@example.com
JIRA_API_TOKEN=your_api_token_here  # Generate at: https://id.atlassian.com/manage-profile/security/api-tokens

# Projects to sync (comma-separated)
JIRA_PROJECTS=PROJECT1,PROJECT2

# Webhook secret (generate random string)
WEBHOOK_SECRET=your_random_secret_here  # Use: openssl rand -hex 32
```

**How to get your JIRA API token:**
1. Go to: https://id.atlassian.com/manage-profile/security/api-tokens
2. Click "Create API token"
3. Give it a name (e.g., "JIRA Analytics PoC")
4. Copy the token and paste it in `.env`

## Step 3: Start Services (2 minutes)

```bash
# Start PostgreSQL and OpenSearch
docker-compose up -d postgres opensearch

# Wait for PostgreSQL to be ready (about 10 seconds)
sleep 10

# Create Metabase database
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "CREATE DATABASE metabase;"
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;"

# Start Metabase
docker-compose up -d metabase

# Run database migrations
python -m src.storage.migrations migrate
```

**Verify services are running:**
```bash
# Should show all services as "Up" or "healthy"
docker-compose ps
```

## Step 4: Run the Demo (3 minutes)

```bash
# Run the interactive demo
python demo.py

# Or for a quick demo (skips backfill)
python demo.py --quick
```

The demo will:
1. ✅ Check prerequisites
2. ✅ Backfill JIRA data
3. ✅ Compute signals
4. ✅ Verify data
5. ✅ Show you how to access everything

## Step 5: Explore! (∞ minutes)

### View Data in Database

```bash
# Connect to PostgreSQL
psql -h localhost -U analytics_user -d jira_analytics
# Password: analytics_pass

# View recent issues
SELECT issue_id, status, summary FROM issues ORDER BY updated_at DESC LIMIT 10;

# Exit
\q
```

### Access the Dashboard

1. Open browser: http://localhost:3000
2. Complete Metabase setup (first time only)
3. Connect to database:
   - Type: `PostgreSQL`
   - Host: `postgres` ⚠️ **IMPORTANT: Use `postgres`, NOT `localhost`**
   - Port: `5432`
   - Database: `jira_analytics`
   - Username: `analytics_user`
   - Password: `analytics_pass`

**Why `postgres` and not `localhost`?**
Metabase is running inside Docker, so it needs to use the Docker network hostname (`postgres`) to connect to the PostgreSQL container. Using `localhost` will fail because that refers to the Metabase container itself, not your host machine.

See [Metabase Setup Guide](docs/METABASE_SETUP.md) for detailed instructions.

### Start the API Server

```bash
# Start the API server
python main.py

# In another terminal, test it
curl http://localhost:8000/status
```

### Setup Webhooks (Optional)

For real-time updates:

1. Start API server: `python main.py`
2. In JIRA: Settings → System → Webhooks → Create
3. Configure:
   - URL: `http://your-server:8000/webhook`
   - Events: `jira:issue_created`, `jira:issue_updated`, `comment_created`, `comment_updated`
   - Secret: Copy from your `.env` file

For local development, use [ngrok](https://ngrok.com/):
```bash
ngrok http 8000
# Use the ngrok URL in JIRA webhook config
```

## What's Next?

### Learn More

- **[Quick Reference](docs/QUICK_REFERENCE.md)** - Command cheat sheet
- **[Usage Guide](docs/USAGE.md)** - Detailed instructions
- **[README](README.md)** - Full documentation

### Common Tasks

**Backfill more data:**
```bash
python demo.py --project YOUR_PROJECT_KEY
```

**Compute signals:**
```bash
curl -X POST http://localhost:8000/compute-signals
```

**View stalled tickets:**
```bash
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT i.issue_id, i.summary, EXTRACT(DAY FROM (NOW() - MAX(c.at))) AS days_stalled 
   FROM issues i 
   LEFT JOIN changelogs c ON i.issue_id = c.issue_id 
   WHERE i.resolution IS NULL 
   GROUP BY i.issue_id, i.summary 
   HAVING MAX(c.at) < NOW() - INTERVAL '7 days' 
   ORDER BY days_stalled DESC 
   LIMIT 10;"
```

**View assignee throughput:**
```bash
psql -h localhost -U analytics_user -d jira_analytics -c \
  "SELECT i.assignee_name, COUNT(*) AS resolved_count 
   FROM issues i 
   JOIN changelogs c ON i.issue_id = c.issue_id 
   WHERE c.field = 'status' 
     AND c.to_val IN ('Done', 'Resolved', 'Closed') 
     AND c.at >= NOW() - INTERVAL '14 days' 
   GROUP BY i.assignee_name 
   ORDER BY resolved_count DESC;"
```

### Troubleshooting

**Services won't start:**
```bash
# Check Docker is running
docker ps

# Check logs
docker-compose logs

# Restart services
docker-compose restart
```

**Database connection fails:**
```bash
# Ensure PostgreSQL is running
docker-compose up -d postgres

# Test connection
psql -h localhost -U analytics_user -d jira_analytics
```

**Authentication fails:**
```bash
# Verify credentials
python examples/connector_demo.py

# Generate new API token
# https://id.atlassian.com/manage-profile/security/api-tokens
```

**Need help?**
- Check [README.md](README.md#troubleshooting) for more troubleshooting
- Review logs: `docker-compose logs -f`
- Enable debug mode: Set `LOG_LEVEL=DEBUG` in `.env`

## Architecture Overview

```
┌─────────────┐
│  JIRA API   │
│  Webhooks   │
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────┐
│     JIRA Connector Service          │
│  • Authentication                   │
│  • Backfill                         │
│  • Webhook Handler                  │
│  • Delta Polling                    │
└──────┬──────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│     Normalization Layer             │
│  • Transform JIRA JSON              │
│  • Extract changelogs               │
│  • Parse comments & sprints         │
└──────┬──────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│     Storage Layer                   │
│  • PostgreSQL (analytics data)      │
│  • OpenSearch (full-text search)    │
└──────┬──────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│     Signals Engine                  │
│  • Cycle Time                       │
│  • Blocked Time                     │
│  • Stalled Tickets                  │
│  • Reopen Rate                      │
│  • Assignee Throughput              │
│  • Untriaged Backlog                │
└──────┬──────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│     Presentation Layer              │
│  • REST API                         │
│  • Metabase Dashboard               │
└─────────────────────────────────────┘
```

## Key Features

✨ **Data Ingestion**
- Initial backfill of historical data
- Real-time webhook events
- Incremental delta polling

📊 **Engineering Signals**
- Cycle time tracking
- Blocked time analysis
- Stalled ticket detection
- Reopen rate monitoring
- Assignee throughput metrics
- Untriaged backlog identification

🔍 **Search & Query**
- Full-text search via OpenSearch
- SQL queries via PostgreSQL
- REST API for programmatic access

📈 **Visualization**
- Metabase dashboards
- Pre-built queries
- Custom metrics

## Success Checklist

After completing this guide, you should be able to:

- ✅ See JIRA issues in the database
- ✅ View computed signals (cycle time, blocked time, etc.)
- ✅ Access the Metabase dashboard
- ✅ Query data via SQL
- ✅ Use the REST API

If any of these don't work, check the [Troubleshooting](#troubleshooting) section or [README.md](README.md#troubleshooting).

## Congratulations! 🎉

You've successfully set up the JIRA Analytics PoC! 

Now you can:
- Monitor team workflow health
- Identify bottlenecks and blockers
- Track engineering metrics
- Make data-driven decisions

Happy analyzing! 📊
