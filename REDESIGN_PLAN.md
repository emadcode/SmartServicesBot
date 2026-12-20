# SmartServicesBot dashboard redesign

## Scope and baseline

The admin interface is served from `docs/admin.html`. Existing tabs, data rendering, assistant conversation and voice playback use the current application endpoints. The public storefront is `docs/index.html`. The running application and Telegram integration are primarily in `bot.py`.

The working copy of `bot.py` was empty at the start of this work. It was subsequently restored to the tracked version before the Nora identity change was applied.

## Backup

A source archive of the starting commit and the local `bot.py` was written to the operating system temporary directory as `SmartServicesBot-source-backup-2c17308b84dd.zip`. The archive passed ZIP integrity checks and the local file hash was verified. This archive does not include a live database snapshot.

## Delivery stages

1. Establish shared typography, colors, spacing and responsive navigation for the existing admin pages.
2. Organize the overview around existing live metrics, date controls, charts and follow-up links.
3. Provide a dedicated Nora workspace using the existing conversation, microphone and neural speech services.
4. Exercise navigation, layout structure, data rendering, voice state and offline behavior with automated tests.
5. Validate actual speech, browser layouts and live integrations in a configured environment. Record any unavailable services and remaining work.

## Acceptance

- Existing business actions and data remain available.
- Charts and counts are derived from existing state and show unavailable values when appropriate.
- Nora uses the existing server neural voice when available and exposes connection and microphone state.
- Keyboard controls and responsive layouts remain usable.
- Live speech, device layouts and end-to-end integrations require a configured browser and running backend.

## Verification record

Automated checks are recorded in `tests/test_dashboard_ui.py` and the Dashboard tests GitHub Actions workflow. Update this section after live verification.

Workspace sources live in `ui/`. Run `python scripts/build_dashboard_workspace.py` after editing them to embed the updated assets in the admin page.

See [the delivery report](REDESIGN_REPORT.md) for verification results and remaining limitations.
