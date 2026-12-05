# SMART SERVICE — System Architecture & Deployment Guide

## 1. Unified Architecture

```
Customer Storefront (GitHub Pages: docs/index.html)
        │
        ├── SmartSync (docs/sync.js)
        ▼
Unified Flask API + Telegram Bot (bot.py — Hosted on Nodaroo 24/7)
        ├── Shared JSON Data & Private GitHub Vault Backup
        ├── Admin Dashboard (GitHub Pages: docs/admin.html)
        ├── Primary & External API Providers (60s independent sync)
        └── Real-Time SMS/Notification Listener (ntfy.sh + SmsForwarder)
```

## 2. Core Public & Admin API Endpoints (`bot.py`)

### Public Storefront Endpoints
- `GET /health` — Server health check.
- `GET /api/public/store` — Live catalog, prices, USD/EGP rate, offers, news, `site_theme`, and `site_layout`.
- `GET /api/public/user/<uid>` — Safe customer wallet balance, order count, and referral summary.
- `POST /api/public/coupon` — Server-side promo code validation.
- `POST /api/public/checkout` — Server-side priced checkout with rate limiting (`_check_public_rate_limit`).
- `GET /api/public/order/<order_id>` — Order status tracking.
- `POST /api/public/tickets` — Customer support ticket submission.
- `POST /api/public/visit` — Live storefront visit heartbeat.

### Admin Dashboard Endpoints (Protected via `_is_admin_web_authorized()`)
- `GET /admin/api/state` — Full live overview, orders, users, deposits, coupons, tickets, audit logs, external providers, bot style, and custom emojis.
- `POST /admin/api/bot-style` — Live Telegram bot menu designer, colors, labels, and animated effects.
- `POST /admin/api/site-appearance` — Admin-only control of public storefront `site_theme` & `site_layout`.
- `GET/POST /admin/api/custom-emojis`, `/import-pack`, `/verify` — Telegram animated emoji studio.
- `POST /admin/api/service-override` — Custom service image upload/URL & metadata overrides.
- `POST /admin/api/external-providers/*` — External Bot API importer and 60s sync controls.

## 3. Required Environment Variables (`.env`)
- `BOT_TOKEN` — Telegram Bot API token.
- `ADMIN_ID` — Primary administrator Telegram ID.
- `MGSTORE_API_KEY` — Primary distributor API key.
- `WEBHOOK_SECRET` — Secret key for payment webhooks.
- `ADMIN_DASHBOARD_KEY` — Admin dashboard authentication key.
- `GH_PAT` — GitHub Personal Access Token for automated private vault backups & `bot-data` sync.
- `GEMINI_API_KEY` *(optional)* — Free Gemini Vision key for automated receipt verification.

## 4. Deployment & Verification
- **Frontend & Admin Dashboard:** Deployed automatically via `.github/workflows/pages.yml` to `https://emadcode.github.io/SmartServicesBot/`.
- **Backend & Telegram Bot:** Hosted 24/7 on Nodaroo (`panel.nodaroo.com/server/74de4347`, Python 3.12, `bot.py`). Automatic GitHub Actions bot runners are disabled (`workflow_dispatch` only) to prevent `409 Conflict`.
- **Automated Verification:** Run `python tests/verify_system.py` before deploying changes.
