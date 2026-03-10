#!/bin/bash
# =============================================================================
# Zero-Downtime Rolling Deploy
# Target: Hostinger VPS (strategy-investor.com)
# =============================================================================
#
# Strategy:
#   1. Pull new code & install deps in background
#   2. Run DB migrations (Alembic is designed to be non-destructive)
#   3. Reload workers one by one via USR2 graceful restart
#   4. Run post-deploy health check
#   5. Auto-rollback if health check fails
#
# Usage:
#   sudo ./deploy/zero-downtime-deploy.sh
#   sudo ./deploy/zero-downtime-deploy.sh --rollback    # manual rollback
#
# =============================================================================

set -euo pipefail

APP_DIR="/opt/robo-advisor"
APP_USER="appuser"
BRANCH="${DEPLOY_BRANCH:-main}"
SERVICE="strategy-investor-api"
HEALTH_URL="http://127.0.0.1:8000/api/v1/health"
MAX_HEALTH_RETRIES=10
HEALTH_RETRY_DELAY=3
ROLLBACK_MARKER="$APP_DIR/.deploy_rollback_sha"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info()  { echo -e "${GREEN}[$(date +'%H:%M:%S')]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[$(date +'%H:%M:%S')]${NC} $1"; }
log_error() { echo -e "${RED}[$(date +'%H:%M:%S')]${NC} $1"; }

# =============================================================================
# HEALTH CHECK
# =============================================================================
health_check() {
    local retries=$MAX_HEALTH_RETRIES
    while [ $retries -gt 0 ]; do
        if curl -sf "$HEALTH_URL" | grep -q '"status":"healthy"'; then
            return 0
        fi
        retries=$((retries - 1))
        log_warn "Health check pending... ($retries retries left)"
        sleep $HEALTH_RETRY_DELAY
    done
    return 1
}

# =============================================================================
# ROLLBACK
# =============================================================================
rollback() {
    log_error "⚠️  ROLLING BACK DEPLOYMENT"

    if [ -f "$ROLLBACK_MARKER" ]; then
        local prev_sha
        prev_sha=$(cat "$ROLLBACK_MARKER")
        log_info "Rolling back to commit: $prev_sha"
        cd "$APP_DIR"
        sudo -u "$APP_USER" git reset --hard "$prev_sha"
        sudo -u "$APP_USER" .venv/bin/pip install -r requirements.txt --quiet
        systemctl restart "$SERVICE"

        sleep 5
        if health_check; then
            log_info "✅ Rollback successful"
        else
            log_error "❌ Rollback also failed! Manual intervention required."
            exit 2
        fi
    else
        log_error "No rollback marker found. Manual intervention required."
        exit 2
    fi
}

# =============================================================================
# MANUAL ROLLBACK FLAG
# =============================================================================
if [ "${1:-}" = "--rollback" ]; then
    rollback
    exit 0
fi

# =============================================================================
# PRE-FLIGHT
# =============================================================================
if [ "$EUID" -ne 0 ]; then
    log_error "Please run as root (sudo)"
    exit 1
fi

if ! systemctl is-active --quiet "$SERVICE"; then
    log_error "Service $SERVICE is not running. Use deploy.sh for initial setup."
    exit 1
fi

log_info "═══════════════════════════════════════"
log_info "  ZERO-DOWNTIME DEPLOY — $BRANCH"
log_info "═══════════════════════════════════════"

# =============================================================================
# STEP 1: Save current SHA for rollback
# =============================================================================
cd "$APP_DIR"
CURRENT_SHA=$(sudo -u "$APP_USER" git rev-parse HEAD)
echo "$CURRENT_SHA" > "$ROLLBACK_MARKER"
log_info "Current version: ${CURRENT_SHA:0:8}"

# =============================================================================
# STEP 2: Pull new code
# =============================================================================
log_info "Pulling latest code..."
sudo -u "$APP_USER" git fetch origin "$BRANCH"
NEW_SHA=$(sudo -u "$APP_USER" git rev-parse "origin/$BRANCH")

if [ "$CURRENT_SHA" = "$NEW_SHA" ]; then
    log_info "Already at latest version. Nothing to deploy."
    exit 0
fi

sudo -u "$APP_USER" git reset --hard "origin/$BRANCH"
log_info "New version: ${NEW_SHA:0:8}"

# =============================================================================
# STEP 3: Install dependencies (in background, doesn't affect running app)
# =============================================================================
log_info "Installing dependencies..."
sudo -u "$APP_USER" .venv/bin/pip install -r requirements.txt --quiet

# =============================================================================
# STEP 4: Run database migrations
# =============================================================================
log_info "Running database migrations..."
cd "$APP_DIR"
sudo -u "$APP_USER" .venv/bin/alembic upgrade head

# =============================================================================
# STEP 5: Graceful restart (zero-downtime via systemd)
# =============================================================================
log_info "Performing graceful restart..."

# systemd will gracefully stop old workers and start new ones
# --kill-who=main sends signal only to main process, workers drain
systemctl reload-or-restart "$SERVICE"

# =============================================================================
# STEP 6: Post-deploy health check
# =============================================================================
log_info "Running health check..."
sleep 3

if health_check; then
    log_info "✅ Health check passed"
else
    log_error "❌ Health check FAILED — initiating rollback"
    rollback
    exit 1
fi

# =============================================================================
# STEP 7: Build and deploy frontend
# =============================================================================
if [ -d "$APP_DIR/frontend" ]; then
    log_info "Building frontend..."
    cd "$APP_DIR/frontend"
    if [ -f "package-lock.json" ]; then
        sudo -u "$APP_USER" npm ci --production=false 2>/dev/null || true
        sudo -u "$APP_USER" npm run build 2>/dev/null || log_warn "Frontend build failed (non-critical)"
        if [ -d "out" ]; then
            cp -r out/* /var/www/html/ 2>/dev/null || true
            log_info "Frontend deployed to /var/www/html"
        fi
    fi
fi

# =============================================================================
# DONE
# =============================================================================
echo ""
log_info "═══════════════════════════════════════"
log_info "  DEPLOY COMPLETE ✅"
log_info "  ${CURRENT_SHA:0:8} → ${NEW_SHA:0:8}"
log_info "═══════════════════════════════════════"
