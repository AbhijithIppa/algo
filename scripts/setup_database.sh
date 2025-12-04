#!/bin/bash
# Database setup script for JIRA Analytics PoC

set -e

echo "=========================================="
echo "JIRA Analytics PoC - Database Setup"
echo "=========================================="
echo ""

# Check if PostgreSQL is running
echo "Checking PostgreSQL connection..."
if docker-compose ps postgres | grep -q "Up"; then
    echo "✓ PostgreSQL is running"
else
    echo "✗ PostgreSQL is not running"
    echo ""
    echo "Starting PostgreSQL..."
    docker-compose up -d postgres
    echo "Waiting for PostgreSQL to be ready..."
    sleep 5
fi

echo ""

# Wait for PostgreSQL to be ready
echo "Waiting for PostgreSQL to accept connections..."
max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if docker-compose exec -T postgres pg_isready -U analytics_user -d jira_analytics > /dev/null 2>&1; then
        echo "✓ PostgreSQL is ready"
        break
    fi
    attempt=$((attempt + 1))
    echo "  Attempt $attempt/$max_attempts..."
    sleep 1
done

if [ $attempt -eq $max_attempts ]; then
    echo "✗ PostgreSQL failed to become ready"
    exit 1
fi

echo ""

# Create Metabase database if it doesn't exist
echo "Setting up Metabase database..."
PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "
SELECT 'CREATE DATABASE metabase'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'metabase')\gexec
" 2>/dev/null || echo "Metabase database already exists"

PGPASSWORD=analytics_pass psql -h localhost -U analytics_user -d postgres -c "
GRANT ALL PRIVILEGES ON DATABASE metabase TO analytics_user;
" 2>/dev/null || echo "Privileges already granted"

echo "✓ Metabase database ready"

echo ""

# Check migration status
echo "Checking migration status..."
python -m src.storage.migrations status

echo ""

# Ask user if they want to run migrations
read -p "Do you want to apply pending migrations? (y/n) " -n 1 -r
echo ""

if [[ $REPLY =~ ^[Yy]$ ]]; then
    echo "Running migrations..."
    python -m src.storage.migrations migrate
    echo ""
    echo "✓ Database setup complete!"
else
    echo "Skipping migrations"
fi

echo ""
echo "=========================================="
echo "Database is ready for use"
echo "=========================================="
