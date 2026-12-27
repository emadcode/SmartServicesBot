# SmartService Operations: review and release gate

## Design rationale
The administrator's main job is to distinguish an incoming payment observation from a verified
ledger credit and resolve requests without losing the surrounding context. The new shell prioritizes
recharge, orders and customers rather than decoration. A compact grouped navigation, a
payment-review queue, a documented provenance strip, one chronological chart workspace,
and an actual Egypt province map replace repeated visual tiles. Nora adopts the same
neutral/petrol identity and a small voice indicator instead of a large glowing portrait.

Research consulted in English: [Stripe dashboard search](https://docs.stripe.com/dashboard/search),
[Linear navigation/UI refresh](https://linear.app/changelog/2026-03-12-ui-refresh),
[Mercury Insights](https://mercury.com/blog/introducing-insights),
[Vercel dashboard navigation](https://vercel.com/changelog/new-dashboard-navigation-available),
[Vercel interface guidance](https://vercel.com/design/guidelines),
[Anthropic frontend-design](https://github.com/anthropics/skills/tree/main/skills/frontend-design),
[Dribbble transaction management](https://dribbble.com/shots/26573263-Transactions-Dashboard-UI-Finance-Expense-Tracking),
[Behance payment design study](https://www.behance.net/gallery/203972171/MPay-Payment-Platform-UIUX-Case-Study).
These are patterns, not templates copied into SmartService. The website-design and UI/UX
skills were applied; the existing vanilla stack is retained (no React or database migration).

## Changed surfaces
- Shared operation chrome, 38 existing tab routes exposed, collapsed sidebar, correct
  logical-direction positioning, compact mobile header/bottom navigation/drawer.
- Sign-in composition, existing key gate and session logic; theme/language controls.
- Finance projections and chart data availability; existing geo data and 27-governorate
  topology, no assumed IP locations; optional Earth scene deferred until expanded.
- Deposit review queue first; observed/verified transfer records first, gateway tools in
  an explicit advanced disclosure. Filters and reference copy are read-only.
- Shared palette/styles/layout applied to existing business sections, and original bot
  studio preset/preview/editor functions retained. The fixture label is explicit.
- Compact Nora, authentic existing voice state, audio level, drawer/sheet controls, voice
  models and API routes unchanged. Voice quality, live mic and provider latency not verified.

## Accessibility and performance evidence (not WCAG certification)
Automated static palette tests cover WCAG text contrast. Measured light: primary text
16.29:1, secondary text 6.37:1, accent on white 6.14:1. Dark: 13.70:1, 8.06:1,
and 7.65:1 respectively. Semantic status pairs exceed 4.5:1 in both palettes.
Keyboard focus styles, drawer modal semantics and keyboard loop, accessible names,
reduced-motion, safe-area and card layouts are implemented. Screen-reader behavior,
focus visibility across every legacy dialog, and actual tap geometry remain to be verified.
Static admin HTML before: 1,259,790 bytes; new: approximately 1,284,021 bytes (+1.9%).
New styles/scripts add bytes; the 1.29MB optional globe texture is deferred, and the
third-party font fetch is removed. Runtime LCP/INP/CLS and actual network timing on the
owner's local Chrome are pending; no improvement percentage is claimed.

## Regression results before PR
86 Python tests passed across dashboard, authorization, cross-channel recharge, real
payments, automatic recharge, archive, request budget, security hardening, voice v2.
Node financial projections, Nora presentation and DOM-emulated shell (38 routes, review
sections, filters, auth delegation, state provenance) passed. The DOM test is not a browser
or screenshot test. No production credential or real customer data was used in testing.

## Required local Chrome matrix
Owner's Windows computer is currently disconnected. Actual user-browser visual validation,
before/after captures, all interactive flows and microphone/audio are PENDING.
Required widths/heights: 320×568, 360×800, 390×844, 430×932, 768×1024, 1024×768,
1280×720, 1366×768, 1440×900, 1920×1080, for AR/EN × light/dark.
Use the explicitly synthetic preview only for QA; no production mutation.
Legacy section content and dynamic translations have been retained where no verified
translation or underlying supported feature exists; a full bilingual/interaction review
is still required. No new financial permissions or Telegram features have been activated.

## Preview
The preview-only build inserts an isolated fixture interceptor and CSP, blocks external API
connections and write methods, and deploys without Pages Functions. The sample login key is
`preview` (never enter your real admin key here). Demo records and the permanent banner are
only in the generated review bundle, never in production docs. The preview workflow targets
only the non-production branch alias and checks the project's production branch is main.

## Release gate
Draft PR only. Verify the local Chrome matrix, fix discovered issues, present screenshots
and review the remaining limitations. Merge/deploy to production only following the owner's
explicit approval. No changes to bot.py, database, gateway, payment configuration or balances.

## Workbench revision after mobile feedback (27 Dec 2026)

The owner rejected the first preview: Nora had a stretched blank transcript, the
first screen hid financial information beneath the assistant, and the overview
felt too similar to the old shell. The second iteration changes the navigation
and reading order rather than only the palette:

- Operations: a single statement surface, actionable review inbox, original
  chart, recent completed balance credits, and verified system-status panel.
  On narrow screens, the review inbox precedes the chart.
- Financial detail: verification metrics, payment methods, recharge and new
  customer history, and audit entries. Geography: the original interactive
  governorate map and optional live globe. The three views reuse existing
  live DOM nodes; no synthetic statistics or new API requests were introduced.
- Contextual routes for payment, orders, bot management, marketing and security.
  Payment hub reads the existing authenticated projection; all real write
  buttons still use their existing permissions and controllers.
- Nora is launched in the mobile header, with compact content-height idle
  state, inline suggestions and single composer. A transcript grows only
  when messages exist; expand/full/minimize remain available. The preview
  explicitly labels voice as unavailable rather than claiming live audio.
- Marine-blue statement and restrained graphite surfaces; independently
  checked text contrast in both themes. Mobile login is its own brand
  composition. Removed the redundant green legacy sync pill; authenticated
  snapshot state and system health retain genuine semantics.

Guidance consulted: [Anthropic frontend design](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md),
[Superpowers verification](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md),
[Vercel performance](https://github.com/vercel-labs/agent-skills/blob/main/skills/react-best-practices/SKILL.md)
(batched DOM work, no framework migration),
[Supabase least privilege](https://github.com/supabase/agent-skills/blob/main/skills/supabase-postgres-best-practices/references/security-privileges.md)
(no database migration; preserve current permissions),
and [Anthropic webapp testing](https://github.com/anthropics/skills/blob/main/skills/webapp-testing/SKILL.md).
New entrypoint test first failed on the old version; it passes on the new
generated preview, including view navigation, payment routes, verification
projection, read-only isolation and denied external requests.
The physical Windows Chrome visual test is still blocked by device connectivity.
`tests/local_chrome_workbench.py` prepares the requested viewport/locale/theme
matrix, screenshots and console logging on the owner's local Chrome only;
it has not been executed yet. Do not treat DOM-emulator tests as visual QA.
No production deployment, permission, balance, payment rule, or API change.
