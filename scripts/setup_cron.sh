#!/usr/bin/env bash
# Set up scheduled ETL and ingestion cron jobs for The Gaffer on EC2.
# Run as ec2-user after setup_postgres.sh and the first ETL run.
#
#   bash scripts/setup_cron.sh
#
# Jobs installed:
#   :05 every hour — etl_v2 snapshot        (live player stats refresh)
#   :00 every hour — check_gw_complete      (triggers gw ETL when a GW finishes)
#   02:15 daily    — backup_db              (pg_dump -> gzip -> S3, 30-day lifecycle)
#   03:37, 15:37   — certbot renew          (HTTPS certificate; no-op until it is near expiry)
#
# Historical backfill (one-time, run manually — one season per day):
#   .venv/bin/python -m pipeline.etl_v2 --mode=backfill --season=2024
#   .venv/bin/python -m pipeline.etl_v2 --mode=backfill --season=2023
#   .venv/bin/python -m pipeline.etl_v2 --mode=backfill --season=2022
set -euo pipefail

APP_DIR="/home/ec2-user/gaffer"
PYTHON="$APP_DIR/.venv/bin/python"
LOG_DIR="/var/log/gaffer"

echo "==> Creating log directory..."
sudo mkdir -p "$LOG_DIR"
sudo chown ec2-user:ec2-user "$LOG_DIR"

# ---------------------------------------------------------------------------
# Build the crontab
# ---------------------------------------------------------------------------
CRONTAB=$(crontab -l 2>/dev/null || true)

add_job() {
    local schedule="$1"
    local cmd="$2"
    local comment="$3"
    local full_line="$schedule $cmd # $comment"
    if echo "$CRONTAB" | grep -qF "$cmd"; then
        echo "  already present: $comment"
    else
        CRONTAB="${CRONTAB}"$'\n'"$full_line"
        echo "  added: $comment"
    fi
}

echo "==> Configuring cron jobs..."

# Snapshot — every hour at :05 to avoid thundering herd at :00
add_job \
    "5 * * * *" \
    "cd $APP_DIR && ENVIRONMENT=production $PYTHON -m pipeline.etl_v2 --mode=snapshot >> $LOG_DIR/etl_snapshot.log 2>&1" \
    "gaffer etl snapshot (hourly)"

# GW completion check — every hour at :00; triggers ETL --mode=gw only when a new
# gameweek finishes. Replaces the old Tuesday-only cron which missed double-GW
# fixtures falling on other weekdays.
add_job \
    "0 * * * *" \
    "cd $APP_DIR && ENVIRONMENT=production $PYTHON -m pipeline.check_gw_complete >> $LOG_DIR/etl_gw.log 2>&1" \
    "gaffer etl gw check (hourly)"

# DB backup — 02:15 UTC daily, off-hour to avoid the hourly snapshot/gw jobs
add_job \
    "15 2 * * *" \
    "cd $APP_DIR && ENVIRONMENT=production $PYTHON -m pipeline.backup_db >> $LOG_DIR/backup_db.log 2>&1" \
    "gaffer db backup (daily)"

# HTTPS certificate — Let's Encrypt certificates last 90 days and the pip install of certbot
# (setup_ec2.sh) adds no renewal timer of its own. certbot only renews when close to expiry,
# so most runs do nothing. Full path: cron and sudo may not have /usr/local/bin on PATH.
add_job \
    "37 3,15 * * *" \
    "sudo /usr/local/bin/certbot renew --quiet --deploy-hook 'systemctl reload nginx' >> $LOG_DIR/certbot.log 2>&1" \
    "gaffer https certificate renewal (twice daily)"

echo "$CRONTAB" | crontab -

echo ""
echo "================================================================"
echo " Cron jobs installed. Verify with: crontab -l"
echo ""
echo " Logs:"
echo "   $LOG_DIR/etl_snapshot.log   — hourly stats sync"
echo "   $LOG_DIR/etl_gw.log          — GW completion check + gw ETL (hourly)"
echo "   $LOG_DIR/backup_db.log        — nightly DB backup"
echo "   $LOG_DIR/certbot.log          — HTTPS certificate renewal (empty = no problems)"
echo ""
echo " One-time historical backfill (run one per day):"
echo "   cd $APP_DIR"
echo "   $PYTHON -m pipeline.etl_v2 --mode=backfill --season=2024"
echo "   $PYTHON -m pipeline.etl_v2 --mode=backfill --season=2023"
echo "   $PYTHON -m pipeline.etl_v2 --mode=backfill --season=2022"
echo "================================================================"
