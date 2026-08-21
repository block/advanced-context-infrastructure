# Changelog

All notable changes to Advanced Context Infrastructure (ACI) are documented
here. The project uses major releases for changes to trust boundaries and
contracts, not only file format changes.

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
