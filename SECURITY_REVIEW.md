# Deployment security review

Before deploying SmartServicesBot, review the exact tree being released with another reviewer and require green **Security review**, **Dashboard tests**, and payment regression/safety checks. Production must keep the last verified backup and must not perform real-money tests or modify customer balances during staging. A private GitHub repository and least-privilege secret access are required for persistence; never copy its data to a public branch, artifacts, logs, or screenshots.

## Credentials
- Real bot, provider, AI, payment and database access credentials belong in GitHub/Cloudflare Secret storage or the server environment, never committed in frontend, .env files or URLs. Use `.env.example` only as a names-only template. No public credentials or customer ledger should be fetched for this review.
- Existing server-only private settings may currently be in use. Do not delete or rotate them blindly: provision the corresponding secrets, validate the server uses the intended value in a controlled deployment, then retire the persisted legacy keys and backups according to retention policy. Provider env precedence already exists for Noor/GitHub; verify Avenor/Binance/other integrations individually before switching an active credential. Do not turn on strict env-only mode until this migration is complete. The scanner checks the current tracked tree for common patterns, not history, entitlements or every possible secret format.
- Login credentials stay in the tab's session only; users may need to log in again after closing it. The webhook credential is no longer sent in the dashboard state or embedded in setup URLs. Existing callers remain accepted for compatibility; migrate them to the authenticated header, then coordinate rotation and retirement of query-token acceptance. Customer reseller keys are provisioned in their own authenticated bot context.

## Access controls
- Scope staff roles to explicit operations. Unknown routes/roles are denied; owner-only security/config/backup/AI credential actions remain available to the owner.
- Bound rate counters; authenticate/limit admin by credential digest and transport peer. Trust Cloudflare forwarded IP only from configured trusted peers (loopback tunnel by default; set TRUSTED_PROXY_CIDRS to exact trusted networks, never wildcard).
- Persist JSON files with private permissions and atomic replacement. Keep private backups and deploy access to the process owner; GitHub secret scopes and actual host ownership/firewall must be verified separately.
- Use isolated fixtures for parser tests and regression cases, never route synthetic evidence to real balances.
