# Changelog

All notable changes to Advanced Context Infrastructure (ACI) are documented
here. The project uses major releases for changes to trust boundaries and
contracts, not only file format changes.

## [4.0.0] — 2026-12-15 (SACI — General Availability)

### Added
- **Earned Autonomy State Machine (`saci_core/autonomy.py` + `./bin/saci autonomy`):** Measured Stage 1–4 promotion gates (`10`-draft Stage 2 rolling window at `< 15%` edit rate and `0` escapes, `14`-day Stage 3 reversible window, instant auto-demotion on any escape, and permanent Stage 4 human-trigger boundaries for external/HR/legal/confidential lanes).
- **Pure-Stdlib OOXML Folder Ingestion (`saci_core/adapters.py`):** `FolderSourceAdapter` now extracts text from `.docx`, `.xlsx`, and `.pptx` files into SQLite FTS5 with zero third-party dependencies.
- **Unfilled Placeholder Hard-`FAIL` Gate (`saci_core/quality.py`):** Gate 2 fails closed on unfilled bracket placeholders (`[tier]`, `[date]`, `[TBD]`, `[name]`, etc.) while preserving markdown links and approval action prefixes.
- **Non-Meeting Calendar Filter (`saci_core/cli.py`):** `saci brief` automatically filters out personal, wellness, focus, and canceled calendar blocks so proactive briefs only target real meetings.
- **Workday Budget Defaults (`saci_core/assess.py`):** Starter configuration now defaults to `80` daily active-hour runs (`06:00–22:00`) with `delivery_policy: disabled` until explicitly enabled.

## [4.0.0-alpha.1] — 2026-12-10 (SACI — Super Advanced Context Infrastructure)

### Added
- **SACI Clean-Room Core (`saci_core/` + `bin/saci`):** Tool-agnostic Python 3.9+ context engine separated strictly from local user vaults (`~/my_saci_vault/`, `chmod 700`).
- **3-Tier External Intake Assessment Wizard (`./bin/saci assess`):** Scans existing MCP servers (Cursor, Claude Desktop, Claude Code, Goose, Codex), installed local CLIs, and local vaults/folders to produce a Context Coverage Scorecard (`Auto-connected`, `One-step connect`, `Drop-in folder`, `Declared blind spots`) and starter `saci.config.json` (`delivery_policy: disabled`).
- **Universal Zero-Lock-In Adapters (`saci_core/adapters.py`):** `FolderSourceAdapter` (Markdown/text/CSV/JSON/transcripts into SQLite FTS5) and pure-stdlib RFC-5545 `IcsCalendarAdapter`.
- **Hybrid Dossier, Contradiction Detector, 3-Gate Quality Stack & Redaction Firewall (`saci_core/dossier.py`, `saci_core/quality.py`):** Verifies completeness, evidence grounding, and clarity/voice while failing closed on restricted HR, legal, and secret patterns.
- **Automated CI & Sanitization Gate (`.github/workflows/saci-v4-ci.yml`, `scripts/sanitize_check.py`, `MIGRATION_V3_TO_V4.md`):** Preserves all v3.0 files intact alongside v4.0 and blocks proprietary/secret leaks on every PR.

## [3.0.0] — 2026-08-20

### Added

- **ACI Control Panel**, a generic optional orchestration layer for scheduled,
  least-privilege collection and local synthesis.
- The v3 architecture path: scheduled triggers → orchestrator → cloud/local
  agent runtime → narrow source skills → immutable packets → local canonical
  vault synthesizer → sealed brief → bounded live delta.
- A non-engineer setup and safety checklist with shadow, canary, emergency-stop,
  and monthly-review procedures.
- An immutable packet contract and JSON Schema with opaque packet IDs,
  idempotency metadata, source aliases, integrity digests, correction through
  superseding packets, and explicit availability states.
- A financial-health packet and guide that always represent YTD through the
  prior closed month, prior-month close, and MTD or an explicit unavailable
  reason.
- Generic configuration covering source allowlists, read-only skills,
  schedules, retries, content-free observability, local synthesis, bounded live
  delta, staged canonical changes, rollout, and rollback.

### Changed

- Multi-agent guidance now separates **read-only scouts** from **local,
  human-gated canonical writers**. Scheduled agents may not write to the vault
  or an external system.
- The output contract now requires `READY`, `DEGRADED`, or `BLOCKED`, explicit
  unavailable states, immutable sealed briefs, and a separate bounded live
  delta.
- README architecture, repository map, guide map, safety model, and adoption
  path now include the Control Panel while preserving file-first Levels 1–3.

### Security and privacy

- Default-deny source allowlists and narrow source skills.
- Least-privilege, short-lived, read-only scout identities.
- No raw transcripts, full source payloads, credentials, private resource links,
  provider source identifiers, or entire-vault copies in packets or cloud logs.
- No cloud copy of the canonical vault.
- No autonomous canonical-vault or external writes.
- Exact-diff human approval and read-back verification for canonical writes.
- Canonical no-self-modification invariant: operational agents cannot alter their governing deterministic tools, tests, baselines, schemas, or acceptance criteria; mechanism maintenance is separate, approved, tested, and versioned.

### Reliability and operations

- End-to-end idempotency and conflict handling.
- Bounded retries only for transient failures.
- Metadata-only observability for schedules, attempts, freshness, validation,
  packet digests, seal results, and write verification.
- Progressive schema-only, shadow, compare, canary, and active rollout stages.
- Kill switch, credential revocation, packet-promotion stop, config/schema
  restoration, and shadow-first rollback path.

### Upgrade notes from v2.2.2

1. Keep an existing Level 1–3 vault local; v3 does not require the Control
   Panel and does not change canonical markdown formats.
2. Copy `templates/control-panel-config.yaml` and leave every source, skill, job,
   and schedule disabled.
3. Validate `templates/packet.schema.json` and the financial packet fixture with
   local tooling.
4. Classify agents by role and remove write scopes from scouts and scheduled
   runtimes.
5. Add one allowlisted, read-only summary source and run in shadow mode.
6. Generate sealed briefs locally and compare them with the existing manual
   workflow.
7. Enable one canary only after idempotency, unavailable states, observability,
   and rollback have been tested.

There are no in-place packet migrations. Historical accepted packets and sealed
briefs retain the schema and policy version under which they were accepted.
