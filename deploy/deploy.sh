#!/bin/bash
# =============================================================================
# Robo-Advisor Production Deployment Script
# Target: <YOUR_VPS_HOST> (strategy-investor.com)
# =============================================================================

set -e  # Exit on error

# Configuration
APP_DIR="/opt/robo-advisor"
APP_USER="appuser"
REPO_URL="git@github.com:your-username/robo-advisor.git"  # Update this
BRANCH="main"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    log_error "Please run as root (sudo)"
    exit 1
fi

log_info "Starting Robo-Advisor deployment..."

# =============================================================================
# STEP 1: System packages
# =============================================================================
log_info "Installing system dependencies..."
apt-get update
apt-get install -y \
    python3.11 \
    python3.11-venv \
    python3.11-dev \
    postgresql \
    postgresql-contrib \
    redis-server \
    nginx \
    certbot \
    python3-certbot-nginx \
    git \
    curl \
    htop \
    logrotate

# =============================================================================
# STEP 2: Create app user
# =============================================================================
if ! id "$APP_USER" &>/dev/null; then
    log_info "Creating application user..."
    useradd -r -m -d "$APP_DIR" -s /bin/bash "$APP_USER"
fi

# =============================================================================
# STEP 3: Setup application directory
# =============================================================================
log_info "Setting up application directory..."

if [ -d "$APP_DIR/.git" ]; then
    log_info "Pulling latest changes..."
    cd "$APP_DIR"
    sudo -u "$APP_USER" git fetch origin
    sudo -u "$APP_USER" git reset --hard "origin/$BRANCH"
else
    log_info "Cloning repository..."
    git clone -b "$BRANCH" "$REPO_URL" "$APP_DIR"
    chown -R "$APP_USER:$APP_USER" "$APP_DIR"
fi

# =============================================================================
# STEP 4: Python virtual environment
# =============================================================================
log_info "Setting up Python virtual environment..."
cd "$APP_DIR"

if [ ! -d ".venv" ]; then
    sudo -u "$APP_USER" python3.11 -m venv .venv
fi

sudo -u "$APP_USER" .venv/bin/pip install --upgrade pip
sudo -u "$APP_USER" .venv/bin/pip install -r requirements.txt

# =============================================================================
# STEP 5: Environment configuration
# =============================================================================
if [ ! -f "$APP_DIR/.env" ]; then
    log_warn ".env file not found! Creating from template..."
    if [ -f "$APP_DIR/.env.example" ]; then
        cp "$APP_DIR/.env.example" "$APP_DIR/.env"
        chown "$APP_USER:$APP_USER" "$APP_DIR/.env"
        chmod 600 "$APP_DIR/.env"
        log_warn "Please edit $APP_DIR/.env with production values!"
    else
        log_error "No .env.example found. Please create .env manually."
    fi
fi

# =============================================================================
# STEP 6: Database setup
# =============================================================================
log_info "Setting up PostgreSQL database..."

# Generate a secure random password if not provided via environment
if [ -z "${DB_PASSWORD:-}" ]; then
    DB_PASSWORD=$(openssl rand -base64 32 | tr -dc 'a-zA-Z0-9!@#%' | head -c 24)
    log_warn "Generated random DB password. Save it securely!"
    log_warn "DB_PASSWORD=$DB_PASSWORD"
fi

# Create database and user if they don't exist
# Validate password contains no shell-special characters
if [[ "$DB_PASSWORD" =~ [\'\"] ]]; then
    log_error "DB_PASSWORD must not contain single or double quotes"
    exit 1
fi
sudo -u postgres psql -v ON_ERROR_STOP=1 <<EOSQL
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'robo_user') THEN
        EXECUTE format('CREATE USER robo_user WITH PASSWORD %L', '$DB_PASSWORD');
    END IF;
END
\$\$;
EOSQL
sudo -u postgres psql -c "CREATE DATABASE robo_advisor OWNER robo_user;" 2>/dev/null || true
sudo -u postgres psql -c "GRANT ALL PRIVILEGES ON DATABASE robo_advisor TO robo_user;" 2>/dev/null || true

log_info "Update DATABASE_URL in .env: postgresql://robo_user:<password>@localhost:5432/robo_advisor"

# Run migrations
log_info "Running database migrations..."
cd "$APP_DIR"
sudo -u "$APP_USER" .venv/bin/alembic upgrade head

# =============================================================================
# STEP 7: Systemd services
# =============================================================================
log_info "Installing systemd services..."

cp "$APP_DIR/deploy/systemd/strategy-investor-api.service" /etc/systemd/system/

systemctl daemon-reload
systemctl enable strategy-investor-api

# =============================================================================
# STEP 8: Nginx configuration
# =============================================================================
log_info "Configuring Nginx..."

cp "$APP_DIR/deploy/nginx/strategy-investor.conf" /etc/nginx/sites-available/strategy-investor

if [ ! -L /etc/nginx/sites-enabled/strategy-investor ]; then
    ln -s /etc/nginx/sites-available/strategy-investor /etc/nginx/sites-enabled/
fi

# Remove default site
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl reload nginx

# =============================================================================
# STEP 9: SSL Certificate
# =============================================================================
log_info "Setting up SSL certificate..."

if [ ! -f "/etc/letsencrypt/live/strategy-investor.com/fullchain.pem" ]; then
    log_warn "SSL certificate not found. Running Certbot..."
    certbot --nginx -d strategy-investor.com -d www.strategy-investor.com --non-interactive --agree-tos --email admin@strategy-investor.com
fi

# =============================================================================
# STEP 10: Log rotation
# =============================================================================
log_info "Setting up log rotation..."

cat > /etc/logrotate.d/robo-advisor << 'EOF'
/opt/robo-advisor/logs/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 0640 appuser appuser
}
EOF

# =============================================================================
# STEP 11: Start services
# =============================================================================
log_info "Starting services..."

systemctl restart strategy-investor-api

# Wait and check status
sleep 5

if systemctl is-active --quiet strategy-investor-api; then
    log_info "✅ Strategy Investor API is running"
else
    log_error "❌ Strategy Investor API failed to start"
    journalctl -u strategy-investor-api -n 20 --no-pager
fi

# =============================================================================
# STEP 12: Firewall
# =============================================================================
log_info "Configuring firewall..."

ufw allow ssh
ufw allow 'Nginx Full'
ufw --force enable

# =============================================================================
# Final output
# =============================================================================
echo ""
log_info "=========================================="
log_info "Deployment complete!"
log_info "=========================================="
echo ""
log_info "Application: https://strategy-investor.com"
log_info "API: https://api.strategy-investor.com"
echo ""
log_info "Useful commands:"
echo "  - Check status: systemctl status strategy-investor-api"
echo "  - View logs: journalctl -u strategy-investor-api -f"
echo "  - Restart app: systemctl restart strategy-investor-api"
echo ""
log_warn "Remember to:"
echo "  1. Edit /opt/robo-advisor/.env with production credentials"
echo "  2. Change PostgreSQL password in the database"
echo "  3. Test webhook endpoints with Stripe CLI"
echo ""
