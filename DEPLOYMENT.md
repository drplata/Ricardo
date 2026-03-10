# 🚀 Strategy Investor - Deployment Guide

## Live Deployment Status

| Environment | URL | Stack | Status |
| ----------- | --- | ----- | ------ |
| **Production** | <https://strategy-investor.com> | Next.js static on VPS | ✅ Live |
| **API** | <https://api.strategy-investor.com> | FastAPI on VPS | ✅ Live |
| **API Docs** | <https://api.strategy-investor.com/docs> | Swagger UI | ✅ Live |

---

## Infrastructure Overview

```text
┌─────────────────────────────────────────────────────────────────────────┐
│                HOSTINGER VPS (<YOUR_VPS_HOST>)                          │
│                      Ubuntu 24.04 LTS - KVM 2                          │
│                                                                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                         Nginx                                    │   │
│  │              Reverse Proxy + SSL (Certbot)                       │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│           │                              │                             │
│           ▼                              ▼                             │
│  ┌─────────────────┐           ┌─────────────────┐                    │
│  │  Next.js Static │           │   FastAPI API    │                    │
│  │  /var/www/html  │           │   Port 8000      │                    │
│  │ strategy-       │           │ api.strategy-    │                    │
│  │ investor.com    │           │ investor.com     │                    │
│  └─────────────────┘           └─────────────────┘                    │
│                                        │                               │
│                          ┌─────────────┼──────────────┐               │
│                          ▼                             ▼               │
│                 ┌─────────────────┐           ┌──────────────┐        │
│                 │ PostgreSQL 16.11│           │   Redis 7    │        │
│                 │ DB: roboadvisor │           │ Sessions &   │        │
│                 │ Port: 5432      │           │ Cache        │        │
│                 └─────────────────┘           └──────────────┘        │
└─────────────────────────────────────────────────────────────────────────┘
```

### Stack Summary

| Component | Technology | Notes |
| --------- | ---------- | ----- |
| Frontend | Next.js (static export) | Built locally, uploaded to VPS |
| API | FastAPI 0.115 + Uvicorn | Managed by systemd (strategy-investor-api) |
| Database | PostgreSQL 16.11 | Local, user `postgres` |
| Cache | Redis 7 | Sessions + API response caching |
| Reverse Proxy | Nginx | SSL via Certbot (auto-renews) |
| AI | Claude (primary), Gemini, Grok (fallback) | Via Anthropic + Google + xAI APIs |
| Market Data | FMP API (300 req/min) | Polygon (secondary), Tiingo (tertiary), yfinance (fallback) |
| Broker | SnapTrade + Paper | Live broker via SnapTrade Connection Portal (50+ brokerages), paper trading |
| Payments | Stripe | Billing & subscriptions |

---

## VPS Access

```bash
# SSH access (credentials in password manager)
ssh root@<YOUR_VPS_HOST>
```

---

## Service Management

### FastAPI Backend

The API runs as a **systemd service** (`strategy-investor-api`) managed by `appuser`
at `/opt/robo-advisor`.  The service unit is in `deploy/systemd/strategy-investor-api.service`.

```bash
# Status
systemctl status strategy-investor-api

# Restart after code updates
systemctl restart strategy-investor-api

# View logs (live stream)
journalctl -u strategy-investor-api -f

# Health check
curl http://localhost:8000/health
```

### Database

```bash
# Connect to PostgreSQL
sudo -u postgres psql roboadvisor

# Quick check
sudo -u postgres psql -c "SELECT count(*) FROM users;" roboadvisor
```

### Redis

```bash
systemctl status redis-server
redis-cli ping  # Should return PONG
```

### Nginx

```bash
nginx -t                           # Test config
systemctl reload nginx             # Reload after config changes
tail -f /var/log/nginx/access.log  # Watch access logs
```

> **Important:** The Nginx config enforces trailing-slash redirects for directory URLs
> (matching Next.js `trailingSlash: true`). RSC `.txt` payload files are blocked unless
> the `_rsc` query parameter is present. Config source: `deploy/nginx/strategy-investor.conf`.

---

## Frontend Deployment (Next.js → VPS)

### Build Process

```bash
cd frontend
npm install
npm run build    # Outputs to out/ directory
```

### Upload to Hostinger

1. Go to **Hostinger hPanel** → **File Manager**
2. Navigate to `public_html/`
3. Delete existing files
4. Upload and extract `frontend-build.zip`
5. Move contents of `out/` to `public_html/` root
6. Delete empty `out/` folder and zip file

### Expected File Structure

```text
public_html/
├── _next/
├── 404.html
├── analysis/
├── crypto/
├── dashboard/
├── index.html
├── login/
├── options/
├── register/
└── strategies/
```

> **Note:** The frontend uses `output: 'export'` (static HTML). All dynamic data
> is fetched client-side from `api.strategy-investor.com`. No Node.js server needed.

---

## Backend Deployment (FastAPI → VPS)

### Deploy Code Updates

```bash
# On VPS (automated via CI/CD pipeline, or manual)
cd /opt/robo-advisor

# Pull latest code
git fetch origin main
git pull --ff-only origin main

# Install any new dependencies
source .venv/bin/activate
pip install -r requirements.txt

# Run migrations if needed
alembic upgrade head

# Restart via systemd
sudo systemctl restart strategy-investor-api

# Verify
curl -f http://localhost:8000/health
```

### Environment Variables

All secrets are stored in `/opt/robo-advisor/.env` (chmod 600, owned by `appuser`).
See `.env.example` for the full list of required variables:

```env
DATABASE_URL=postgresql://postgres:PASSWORD@localhost:5432/roboadvisor
REDIS_URL=redis://localhost:6379/0
FMP_API_KEY=xxx
ANTHROPIC_API_KEY=xxx
STRIPE_SECRET_KEY=xxx
SNAPTRADE_CLIENT_ID=xxx
SNAPTRADE_CONSUMER_KEY=xxx
BROKER_ENCRYPTION_KEY=xxx
SNAPTRADE_REDIRECT_URI=https://strategy-investor.com/broker/callback/
# Note: Alpaca Direct was removed in v7.0.1. All real brokerage connections
# go through SnapTrade's Connection Portal (50+ brokerages supported).
JWT_SECRET_KEY=xxx
SMTP_HOST=smtp.hostinger.com
SMTP_PORT=465
SMTP_USER=noreply@strategy-investor.com
```

---

## SSL Certificates

SSL certificates are managed by Certbot and auto-renew.

```bash
certbot certificates       # Check certificate status
certbot renew              # Manual renewal (if needed)
```

### Covered Domains

- ✅ api.strategy-investor.com
- ✅ strategy-investor.com

---

## DNS Configuration

### DNS Records (Hostinger DNS Manager)

| Type | Name | Points To | Purpose |
| ---- | ---- | --------- | ------- |
| A | @ | Hostinger IP | Main site (static frontend) |
| A | api | VPS IP | API server |
| CNAME | www | strategy-investor.com | www redirect |

---

## Docker (Local Development Only)

Docker is available for **local development** but is **not used in production**.

```bash
# Start all services locally
docker compose up --build

# Run database migrations
docker compose --profile migrate run migrate

# Debug with VS Code debugger
docker compose -f compose.debug.yaml up --build
```

---

## Monitoring & Health Checks

### API Health

```bash
curl https://api.strategy-investor.com/health
```

Expected response:

```json
{
  "status": "healthy",
  "version": "7.0.1",
  "environment": "production"
}
```

---

## Backup & Recovery

### Database Backup

```bash
# Create backup (on VPS)
sudo -u postgres pg_dump roboadvisor > ~/backup_$(date +%Y%m%d).sql

# Restore backup
sudo -u postgres psql roboadvisor < backup_20260206.sql
```

### Application Backup

```bash
tar -czvf robo-advisor-backup.tar.gz /opt/robo-advisor/
```

---

## Troubleshooting

### API Not Responding

```bash
# Check if the service is running
systemctl status strategy-investor-api

# Check logs
journalctl -u strategy-investor-api --since "1 hour ago" --no-pager

# Restart via systemd
sudo systemctl restart strategy-investor-api

# Verify
curl -f http://localhost:8000/health
```

### Database Connection Issues

```bash
systemctl status postgresql
sudo -u postgres psql -c "SELECT 1;" roboadvisor
```

### High Memory Usage

```bash
free -h
ps aux --sort=-%mem | head -10
```

---

## Maintenance Scripts

```bash
# Refresh strategy alignments + performance snapshots (weekly)
cd /opt/robo-advisor && .venv/bin/python scripts/refresh_alignments.py

# Refresh fundamental data cache
.venv/bin/python scripts/refresh_fundamental_cache.py init --universe sp500_top

# Refresh universe data
.venv/bin/python scripts/refresh_universes.py

# Seed strategies, factors, and asset class relationships
.venv/bin/python scripts/seed_strategies.py

# Seed data provider field mappings (FMP, yfinance, Polygon, Tiingo)
.venv/bin/python scripts/seed_provider_mappings.py

# Seed KPI definitions
.venv/bin/python scripts/seed_kpis.py

# Seed platform config and system config
.venv/bin/python scripts/seed_platform_config.py

# Seed book recommendations per strategy category
.venv/bin/python scripts/seed_book_recommendations.py

# Seed AI provider config, system settings, banners, alerts
.venv/bin/python scripts/seed_app_defaults.py
```

---

## Security Checklist

- [x] SSL/TLS enabled on all endpoints (Certbot)
- [x] `.env` file permissions restricted (`chmod 600`)
- [x] Database credentials not in code
- [x] API rate limiting enabled
- [x] CORS configured for allowed origins only
- [x] JWT token authentication with expiry
- [x] Password hashing with Argon2
- [x] SQL injection protection (SQLAlchemy ORM)
- [x] Non-root user in Docker container

### 🔑 Pre-Launch: Rotate All API Keys & Secrets

> **Before go-live**, the following credentials **must be rotated**. They were
> previously committed to version control in `scripts/robo-advisor-api.service`
> (now sanitised) and `deploy/backup-roboadvisor.sh` (now sanitised).

| Secret | Where to regenerate | Update in `.env` key |
|--------|---------------------|----------------------|
| Anthropic API key (`sk-ant-api03-…`) | <https://console.anthropic.com/> | `ANTHROPIC_API_KEY` |
| xAI / Grok API key (`xai-…`) | <https://console.x.ai/> | `GROK_API_KEY`, `XAI_API_KEY` |
| FMP API key (`V3EQzej8…`) | <https://financialmodelingprep.com/developer/docs/dashboard> | `FMP_API_KEY` |
| PostgreSQL password (`Str4t3gy…`) | `ALTER USER roboadvisor WITH PASSWORD '…';` | `DATABASE_URL` |
| JWT secret key | `python -c 'import secrets; print(secrets.token_hex(32))'` | `JWT_SECRET_KEY` |

After rotating, verify the new values are **only** in the server's `/opt/robo-advisor/.env`
(chmod 600, owned by `appuser`). Never commit real secrets to the repository.

---

## Future Improvements

- [x] Set up systemd service for uvicorn auto-restart
- [x] Set up log rotation for uvicorn logs
- [x] CI/CD pipeline for automated deployments (GitHub Actions)
- [ ] Add cron jobs for daily data refresh
- [ ] Add monitoring/alerting (e.g., UptimeRobot or similar)
- [ ] Migrate to artifact-based deploys (no git pull on VPS)

---

Last updated: February 14, 2026
