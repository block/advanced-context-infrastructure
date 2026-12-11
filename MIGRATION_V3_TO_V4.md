# Upgrading From ACI v3.0 to SACI v4.0

**Repository:** `github.com/block/advanced-context-infrastructure` (Apache-2.0)

Before merging SACI v4.0 onto `main`, preserve the v3.0 release cleanly on a dedicated tag and branch (`v3.0-final` / `release/v3.x`) so existing v3 users keep a stable baseline with zero breaking changes.

## What Changes in v4.0 (SACI)
1. **Three strictly separated layers:** Core code (`saci_core/`) never mixes with your private vault (`~/my_saci_vault/`). Engine upgrades never touch personal memory.
2. **External Intake Assessment Wizard (`./bin/saci assess`):** Replaces manual connector setup with a 3-tier read-only scanner for existing MCP servers, authenticated CLIs, and local vaults, producing an explicit Context Coverage Scorecard and declared blind spots.
3. **Universal zero-lock-in adapters:** `FolderSourceAdapter` (Markdown/text/CSV/JSON/transcripts into SQLite FTS5) and pure-stdlib `IcsCalendarAdapter` (RFC-5545 `.ics` feeds).
4. **3-Gate Quality Stack + Configurable Redaction Firewall:** Every proactive brief or draft clears Completeness, Evidence Grounding, and Clarity/Voice linting before delivery, with a fail-closed Redaction Firewall and a single-line kill switch (`delivery_policy: disabled`).
5. **Automated CI Sanitization Gate:** Every PR runs `scripts/sanitize_check.py` + cross-version unit tests (`Python 3.9` and `3.12`).

## Rollback Plan
If any v4.0 regression surfaces after publication:
1. Keep the `v3.0-final` release tag intact as the fallback install ref.
2. Revert the v4.0 release tag on `main` and patch in a staging branch before re-tagging.
3. Because user vaults stay strictly local (`~/my_saci_vault/`), reverting code never touches user data.
