"""Database migration runner for JIRA Analytics PoC.

This module handles running SQL migration files in order to set up
the database schema for the analytics store.
"""

import os
import sys
import logging
from pathlib import Path
from typing import List, Tuple
import psycopg2
from psycopg2.extensions import connection

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.storage.db import DatabaseConnection

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MigrationRunner:
    """Handles database schema migrations."""
    
    def __init__(self, db: DatabaseConnection):
        """Initialize migration runner.
        
        Args:
            db: DatabaseConnection instance
        """
        self.db = db
        self.migrations_dir = Path(__file__).parent / 'sql_migrations'
        
    def _create_migrations_table(self, conn: connection) -> None:
        """Create migrations tracking table if it doesn't exist.
        
        Args:
            conn: Database connection
        """
        with conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    id SERIAL PRIMARY KEY,
                    migration_name VARCHAR(255) UNIQUE NOT NULL,
                    applied_at TIMESTAMP DEFAULT NOW()
                )
            """)
            conn.commit()
            logger.info("Migrations tracking table ready")
    
    def _get_applied_migrations(self, conn: connection) -> List[str]:
        """Get list of already applied migrations.
        
        Args:
            conn: Database connection
            
        Returns:
            List of migration names that have been applied
        """
        with conn.cursor() as cur:
            cur.execute("SELECT migration_name FROM schema_migrations ORDER BY id")
            return [row[0] for row in cur.fetchall()]
    
    def _get_pending_migrations(self) -> List[Tuple[str, Path]]:
        """Get list of pending migration files.
        
        Returns:
            List of tuples (migration_name, file_path) for pending migrations
        """
        if not self.migrations_dir.exists():
            logger.warning(f"Migrations directory not found: {self.migrations_dir}")
            return []
        
        # Get all .sql files sorted by name
        migration_files = sorted(self.migrations_dir.glob('*.sql'))
        
        migrations = []
        for file_path in migration_files:
            migration_name = file_path.stem
            migrations.append((migration_name, file_path))
        
        return migrations
    
    def _apply_migration(self, conn: connection, migration_name: str, file_path: Path) -> None:
        """Apply a single migration file.
        
        Args:
            conn: Database connection
            migration_name: Name of the migration
            file_path: Path to the migration SQL file
        """
        logger.info(f"Applying migration: {migration_name}")
        
        # Read migration SQL
        with open(file_path, 'r') as f:
            sql = f.read()
        
        # Execute migration
        with conn.cursor() as cur:
            try:
                cur.execute(sql)
                
                # Record migration as applied
                cur.execute(
                    "INSERT INTO schema_migrations (migration_name) VALUES (%s)",
                    (migration_name,)
                )
                
                conn.commit()
                logger.info(f"✓ Migration applied successfully: {migration_name}")
                
            except psycopg2.Error as e:
                conn.rollback()
                logger.error(f"✗ Failed to apply migration {migration_name}: {e}")
                raise
    
    def run_migrations(self, dry_run: bool = False) -> None:
        """Run all pending migrations.
        
        Args:
            dry_run: If True, only show what would be done without applying
        """
        logger.info("Starting database migrations...")
        
        with self.db.get_connection() as conn:
            # Create migrations tracking table
            self._create_migrations_table(conn)
            
            # Get applied and pending migrations
            applied = self._get_applied_migrations(conn)
            all_migrations = self._get_pending_migrations()
            
            # Filter to only pending migrations
            pending = [
                (name, path) for name, path in all_migrations 
                if name not in applied
            ]
            
            if not pending:
                logger.info("No pending migrations. Database is up to date.")
                return
            
            logger.info(f"Found {len(pending)} pending migration(s)")
            
            if dry_run:
                logger.info("DRY RUN - Would apply the following migrations:")
                for name, _ in pending:
                    logger.info(f"  - {name}")
                return
            
            # Apply each pending migration
            for migration_name, file_path in pending:
                self._apply_migration(conn, migration_name, file_path)
            
            logger.info(f"✓ All migrations completed successfully ({len(pending)} applied)")
    
    def rollback_last_migration(self) -> None:
        """Rollback the last applied migration.
        
        Note: This is a simple implementation that just removes the tracking record.
        For production use, you would want to implement proper down migrations.
        """
        logger.warning("Rollback functionality is not fully implemented")
        logger.warning("This will only remove the migration tracking record")
        
        with self.db.get_connection() as conn:
            with conn.cursor() as cur:
                # Get last migration
                cur.execute("""
                    SELECT migration_name 
                    FROM schema_migrations 
                    ORDER BY id DESC 
                    LIMIT 1
                """)
                result = cur.fetchone()
                
                if not result:
                    logger.info("No migrations to rollback")
                    return
                
                migration_name = result[0]
                
                # Remove tracking record
                cur.execute(
                    "DELETE FROM schema_migrations WHERE migration_name = %s",
                    (migration_name,)
                )
                conn.commit()
                
                logger.info(f"Rolled back migration tracking for: {migration_name}")
                logger.warning("Note: Database schema changes were NOT reverted")
    
    def show_status(self) -> None:
        """Show migration status."""
        logger.info("Migration Status:")
        logger.info("-" * 60)
        
        with self.db.get_connection() as conn:
            self._create_migrations_table(conn)
            
            applied = self._get_applied_migrations(conn)
            all_migrations = self._get_pending_migrations()
            
            if not all_migrations:
                logger.info("No migration files found")
                return
            
            for name, _ in all_migrations:
                status = "✓ APPLIED" if name in applied else "✗ PENDING"
                logger.info(f"{status:12} {name}")
            
            logger.info("-" * 60)
            logger.info(f"Total: {len(all_migrations)} migrations")
            logger.info(f"Applied: {len(applied)}")
            logger.info(f"Pending: {len(all_migrations) - len(applied)}")


def main():
    """Main entry point for migration runner."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Run database migrations')
    parser.add_argument(
        'command',
        choices=['migrate', 'status', 'rollback'],
        help='Command to execute'
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show what would be done without applying changes'
    )
    
    args = parser.parse_args()
    
    # Initialize database connection
    db = DatabaseConnection()
    
    try:
        db.initialize_pool()
        
        # Check database connectivity
        if not db.health_check():
            logger.error("Database health check failed. Cannot proceed with migrations.")
            sys.exit(1)
        
        logger.info("Database connection established")
        
        # Create migration runner
        runner = MigrationRunner(db)
        
        # Execute command
        if args.command == 'migrate':
            runner.run_migrations(dry_run=args.dry_run)
        elif args.command == 'status':
            runner.show_status()
        elif args.command == 'rollback':
            if args.dry_run:
                logger.info("DRY RUN - Would rollback last migration")
            else:
                runner.rollback_last_migration()
        
    except Exception as e:
        logger.error(f"Migration failed: {e}")
        sys.exit(1)
    finally:
        db.close_pool()


if __name__ == '__main__':
    main()
