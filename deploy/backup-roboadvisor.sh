#!/bin/bash
# =============================================================================
# Robo-Advisor Database Backup Script
# Runs daily via cron, keeps 7 days of backups
#
# Prerequisites:
#   - PGPASSWORD must be set in the environment (e.g. via cron env or .pgpass)
#   - Or use a ~/.pgpass file: localhost:5432:roboadvisor:roboadvisor:<password>
#
# Cron example:
#   PGPASSWORD='<your-password>' 0 2 * * * /opt/robo-advisor/deploy/backup-roboadvisor.sh >> /var/log/robo-advisor-backup.log 2>&1
# =============================================================================

set -euo pipefail

BACKUP_DIR=/var/backups/postgres
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/roboadvisor_${DATE}.sql.gz"

# Ensure backup directory exists
mkdir -p "$BACKUP_DIR"

# Verify credentials are available
if [ -z "${PGPASSWORD:-}" ] && [ ! -f "$HOME/.pgpass" ]; then
    echo "$(date): ERROR: No database credentials found."
    echo "  Set PGPASSWORD environment variable or configure ~/.pgpass"
    exit 1
fi

# Create backup
if pg_dump -U roboadvisor -h localhost roboadvisor | gzip > "$BACKUP_FILE"; then
    echo "$(date): Backup created: $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"
    # Delete backups older than 7 days
    find "$BACKUP_DIR" -name 'roboadvisor_*.sql.gz' -mtime +7 -delete
else
    echo "$(date): Backup FAILED"
    rm -f "$BACKUP_FILE"  # Clean up partial file
    exit 1
fi
