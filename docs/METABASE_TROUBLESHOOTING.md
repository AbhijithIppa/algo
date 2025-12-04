# Metabase Troubleshooting Guide

## Common Issues and Solutions

### Issue: "Hmm, we couldn't connect to the database"

**Symptom:** When trying to connect Metabase to PostgreSQL, you get an error saying "Make sure your Host and Port settings are correct."

**Root Cause:** You're using `localhost` as the host, but Metabase is running inside Docker.

**Solution:**

Use `postgres` as the host instead of `localhost`:

```
✗ WRONG:
Host: localhost

✓ CORRECT:
Host: postgres
```

**Why?**

- Metabase is running inside a Docker container
- Docker containers have their own network namespace
- `localhost` inside the Metabase container refers to the container itself, not your host machine
- Docker Compose creates a network where containers can reach each other by service name
- The PostgreSQL service is named `postgres` in docker-compose.yml
- Therefore, Metabase must use `postgres` as the hostname

**Full Connection Details:**

```
Database type: PostgreSQL
Name: JIRA Analytics
Host: postgres          ← Use this, NOT localhost
Port: 5432
Database name: jira_analytics
Username: analytics_user
Password: analytics_pass
```

### Issue: Metabase Container Keeps Restarting

**Symptom:** `docker-compose ps` shows Metabase constantly restarting.

**Root Cause:** The `metabase` database doesn't exist in PostgreSQL.

**Solution:**

1. Create the metabase database:
   ```bash
   PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "CREATE DATABASE metabase;"
   PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;"
   ```

2. Restart Metabase:
   ```bash
   docker-compose restart metabase
   ```

3. Check logs:
   ```bash
   docker-compose logs metabase --tail 50
   ```

### Issue: Can Connect from pgAdmin but not Metabase

**Symptom:** pgAdmin can connect to PostgreSQL using `localhost`, but Metabase cannot.

**Explanation:**

- pgAdmin is running on your host machine → uses `localhost`
- Metabase is running in Docker → uses `postgres`

**Solution:**

This is expected behavior. Use:
- `localhost` for tools running on your host (pgAdmin, psql, Python scripts)
- `postgres` for services running in Docker (Metabase, connector service)

### Issue: "Database 'metabase' does not exist"

**Symptom:** Metabase logs show: `FATAL: database "metabase" does not exist`

**Solution:**

Metabase needs its own database to store its configuration. Create it:

```bash
# Create metabase database
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "CREATE DATABASE metabase;"

# Grant privileges
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;"

# Restart Metabase
docker-compose restart metabase
```

Or use the setup script:
```bash
./scripts/setup_metabase_db.sh
```

### Issue: Connection Works but No Tables Visible

**Symptom:** Metabase connects successfully but shows no tables.

**Possible Causes:**

1. **Wrong database name:** Make sure you're connecting to `jira_analytics`, not `metabase`
2. **Migrations not run:** Tables don't exist yet
3. **No data:** Tables exist but are empty

**Solution:**

1. Verify you're connecting to the correct database:
   ```
   Database name: jira_analytics  ← Not 'metabase'
   ```

2. Check if migrations are applied:
   ```bash
   python -m src.storage.migrations status
   ```

3. Run migrations if needed:
   ```bash
   python -m src.storage.migrations migrate
   ```

4. Verify tables exist:
   ```bash
   psql -h localhost -U analytics_user -d jira_analytics -c "\dt"
   ```

5. In Metabase, click "Sync database schema now" in the database settings

### Issue: Metabase Shows Old Data

**Symptom:** Dashboard shows outdated information.

**Solution:**

1. Manually sync the database:
   - Go to Settings → Admin → Databases
   - Click on "JIRA Analytics"
   - Click "Sync database schema now"
   - Click "Re-scan field values now"

2. Set up automatic syncing:
   - In database settings, enable "Scan for filter values"
   - Set scan frequency (e.g., every hour)

3. Refresh the dashboard:
   - Click the refresh icon on the dashboard
   - Or set up auto-refresh in dashboard settings

### Issue: Metabase Performance is Slow

**Symptom:** Queries take a long time to run.

**Solutions:**

1. **Add database indexes:**
   ```bash
   python scripts/verify_schema.py
   ```
   This will check if all recommended indexes are in place.

2. **Limit date ranges:**
   - Add date filters to your queries
   - Use "Last 30 days" instead of "All time"

3. **Use cached results:**
   - In Metabase, enable query caching
   - Set appropriate cache duration (e.g., 1 hour)

4. **Optimize queries:**
   - Use the pre-built queries from `metabase_queries.json`
   - These are optimized for performance

### Issue: Cannot Access Metabase at localhost:3000

**Symptom:** Browser shows "This site can't be reached" when accessing http://localhost:3000

**Solutions:**

1. **Check if Metabase is running:**
   ```bash
   docker-compose ps metabase
   ```
   Should show "Up" status.

2. **Check if port is already in use:**
   ```bash
   lsof -i :3000
   ```
   If another service is using port 3000, stop it or change Metabase port in docker-compose.yml

3. **Check Metabase logs:**
   ```bash
   docker-compose logs metabase --tail 50
   ```
   Look for startup errors.

4. **Restart Metabase:**
   ```bash
   docker-compose restart metabase
   ```

5. **Wait for startup:**
   Metabase can take 30-60 seconds to start. Check health:
   ```bash
   curl http://localhost:3000/api/health
   ```

### Verification Checklist

Use this checklist to verify your Metabase setup:

- [ ] PostgreSQL is running: `docker-compose ps postgres`
- [ ] Metabase database exists: `psql -h localhost -U analytics_user -d postgres -c "\l" | grep metabase`
- [ ] Metabase is running: `docker-compose ps metabase`
- [ ] Metabase is accessible: Open http://localhost:3000
- [ ] Database connection uses `postgres` as host (not `localhost`)
- [ ] Database connection uses `jira_analytics` as database name
- [ ] Migrations are applied: `python -m src.storage.migrations status`
- [ ] Tables are visible in Metabase
- [ ] Sample query returns data

### Quick Test Query

After connecting Metabase to the database, try this query to verify everything works:

```sql
SELECT COUNT(*) as total_issues,
       COUNT(DISTINCT project) as projects,
       COUNT(DISTINCT status) as statuses
FROM issues;
```

If this returns results, your connection is working correctly!

### Getting Help

If you're still having issues:

1. **Check all logs:**
   ```bash
   docker-compose logs
   ```

2. **Verify network connectivity:**
   ```bash
   docker-compose exec metabase ping postgres
   ```

3. **Test database connection from Metabase container:**
   ```bash
   docker-compose exec metabase bash
   # Inside container:
   apt-get update && apt-get install -y postgresql-client
   psql -h postgres -U analytics_user -d jira_analytics
   ```

4. **Review documentation:**
   - [Metabase Setup Guide](METABASE_SETUP.md)
   - [Usage Guide](USAGE.md)
   - [README](../README.md)

5. **Enable debug logging:**
   In docker-compose.yml, add to metabase environment:
   ```yaml
   MB_DB_CONNECTION_TIMEOUT_MS: 10000
   MB_JETTY_REQUEST_LOG: true
   ```
