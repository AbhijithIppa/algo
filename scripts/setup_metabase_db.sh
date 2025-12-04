#!/bin/bash
# Script to create the Metabase database in PostgreSQL

set -e

echo "Creating Metabase database..."

# Wait for PostgreSQL to be ready
echo "Waiting for PostgreSQL to be ready..."
until PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d jira_analytics -c '\q' 2>/dev/null; do
  echo "PostgreSQL is unavailable - sleeping"
  sleep 2
done

echo "PostgreSQL is ready!"

# Create metabase database
echo "Creating metabase database..."
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d jira_analytics -c "
SELECT 'CREATE DATABASE metabase'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'metabase')\gexec
" || echo "Database might already exist, continuing..."

# Grant privileges
echo "Granting privileges..."
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "
GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;
" || echo "Privileges might already be granted, continuing..."

echo "✓ Metabase database setup complete!"
echo ""
echo "You can now start Metabase:"
echo "  docker-compose up -d metabase"
