#!/usr/bin/env python3
"""End-to-end clean-room tests for Public SACI (ACI v4.0) on a synthetic non-enterprise laptop."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from saci_core.adapters import FolderSourceAdapter, IcsCalendarAdapter  # noqa: E402
from saci_core.assess import render_scorecard_text, run_assessment  # noqa: E402
from saci_core.dossier import build_dossier  # noqa: E402
from saci_core.quality import evaluate_redaction, run_quality_gates  # noqa: E402
from saci_core.store import LocalContextStore  # noqa: E402
from scripts.sanitize_check import scan_repo  # noqa: E402


class TestPublicSaciCleanRoom(unittest.TestCase):
    def test_sanitize_check_zero_findings(self):
        hits = scan_repo(ROOT)
        self.assertEqual(hits, [], f"Sanitization leaks detected: {hits}")

    def test_external_user_end_to_end_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td) / "home"
            (fake_home / ".cursor").mkdir(parents=True)
            (fake_home / ".cursor" / "mcp.json").write_text(
                json.dumps({"mcpServers": {"github": {"type": "stdio"}, "notion": {"type": "http"}}}),
                encoding="utf-8",
            )
            obsidian = fake_home / "Documents" / "MyNotes"
            (obsidian / ".obsidian").mkdir(parents=True)
            (obsidian / "q1_plan_v1.md").write_text(
                "# Q1 Launch Plan v1\nBudget estimate is $2.0M for Q1 cloud migration.\n",
                encoding="utf-8",
            )
            (obsidian / "q1_plan_v2.md").write_text(
                "# Q1 Launch Plan v2\nUpdated Q1 cloud migration forecast is $3.4M after security scope.\n",
                encoding="utf-8",
            )
            ics = Path(td) / "cal.ics"
            ics.write_text(
                "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:ev-001\nSUMMARY:Q1 Launch Plan Review\n"
                "DTSTART:20270112T150000Z\nATTENDEE:mailto:alex@example.com\n"
                "DESCRIPTION:Review updated budget and security scope.\nEND:VEVENT\nEND:VCALENDAR\n",
                encoding="utf-8",
            )

            # 1. External Intake Assessment Wizard discovers Obsidian + Cursor MCPs & declares blind spots
            assessment = run_assessment(home_dir=str(fake_home))
            self.assertGreaterEqual(assessment["summary"]["mcp_servers_found"], 2)
            self.assertGreaterEqual(assessment["summary"]["auto_connected_count"], 3)
            self.assertGreater(assessment["summary"]["declared_blind_spots_count"], 0)
            scorecard = render_scorecard_text(assessment)
            self.assertIn("Context Coverage Scorecard", scorecard)
            self.assertIn("Declared Blind Spots", scorecard)

            # 2. Local SQLite FTS5 ingest via FolderSourceAdapter + IcsCalendarAdapter
            vault_dir = Path(td) / "my_saci_vault"
            store = LocalContextStore(str(vault_dir))
            f_res = FolderSourceAdapter(str(obsidian)).ingest(store)
            self.assertEqual(f_res["upserted"], 2)
            i_res = IcsCalendarAdapter(str(ics)).ingest(store)
            self.assertEqual(i_res["events_parsed"], 1)

            # 3. Hybrid Dossier + Contradiction Detection catches $2.0M vs $3.4M spread
            dossier = build_dossier(store, topic="Q1 Launch Plan")
            self.assertGreaterEqual(dossier["evidence_count"], 2)
            self.assertTrue(any(c["type"] == "dollar_spread" for c in dossier["contradictions"]))

            # 4. Quality Gates pass grounded numbers and Redaction Firewall blocks HR/secrets
            g_ok = run_quality_gates("Budget rose from $2.0M to $3.4M after security scope.", dossier)
            self.assertEqual(g_ok["overall"], "PASS")
            fw = evaluate_redaction("Performance Calibration Review", "Performance calibration and severance options.", time_label="2:00 PM")
            self.assertTrue(fw["blocked"])
            self.assertIn("hr_personnel", fw["categories"])
            self.assertNotIn("Performance Calibration", fw["safe_pointer"])
            self.assertIn("Confidential Sync", fw["safe_pointer"])

    def test_cleared_and_deleted_notes_pruned_from_fts_and_upcoming_events_not_crowded(self):
        import io
        from contextlib import redirect_stdout
        from saci_core.cli import cmd_brief

        with tempfile.TemporaryDirectory() as td:
            notes = Path(td) / "notes"
            notes.mkdir()
            n_clear = notes / "alpha_secret.md"
            n_del = notes / "beta_delete.md"
            n_keep = notes / "gamma_keep.md"
            n_clear.write_text("# Alpha\nUniqueTokenClearable roadmap details.\n", encoding="utf-8")
            n_del.write_text("# Beta\nUniqueTokenDeletable budget details.\n", encoding="utf-8")
            n_keep.write_text("# Gamma\nUniqueTokenRetained launch details.\n", encoding="utf-8")

            vault_dir = Path(td) / "vault"
            store = LocalContextStore(str(vault_dir))
            r1 = FolderSourceAdapter(str(notes)).ingest(store)
            self.assertEqual(r1["upserted"], 3)
            self.assertEqual(build_dossier(store, topic="UniqueTokenClearable")["evidence_count"], 1)
            self.assertEqual(build_dossier(store, topic="UniqueTokenDeletable")["evidence_count"], 1)

            # Clear one note to empty and delete the second note from disk -> re-ingest MUST prune both from FTS5!
            n_clear.write_text("", encoding="utf-8")
            n_del.unlink()
            r2 = FolderSourceAdapter(str(notes)).ingest(store)
            self.assertEqual(r2["deleted"], 2)
            self.assertEqual(build_dossier(store, topic="UniqueTokenClearable")["evidence_count"], 0)
            self.assertEqual(build_dossier(store, topic="UniqueTokenDeletable")["evidence_count"], 0)
            self.assertEqual(build_dossier(store, topic="UniqueTokenRetained")["evidence_count"], 1)

            # 12 historical events MUST NOT crowd an upcoming meeting out of `saci brief`
            ics_lines = ["BEGIN:VCALENDAR"]
            for i in range(12):
                ics_lines.extend([
                    "BEGIN:VEVENT",
                    f"UID:past-{i:02d}",
                    f"SUMMARY:Historical Sync {i}",
                    f"DTSTART:202401{i + 1:02d}T150000Z",
                    "END:VEVENT",
                ])
            ics_lines.extend([
                "BEGIN:VEVENT",
                "UID:future-01",
                "SUMMARY:Upcoming Gamma Launch Review",
                "DTSTART:20300615T150000Z",
                "END:VEVENT",
                "END:VCALENDAR",
            ])
            ics_path = Path(td) / "history_plus_future.ics"
            ics_path.write_text("\n".join(ics_lines) + "\n", encoding="utf-8")
            IcsCalendarAdapter(str(ics_path)).ingest(store)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cmd_brief(str(vault_dir), topic=None, dry_run=True)
            self.assertEqual(rc, 0)
            briefs = json.loads(buf.getvalue())
            titles = [b["title"] for b in briefs]
            self.assertIn("Upcoming Gamma Launch Review", titles)
            self.assertFalse(any(t.startswith("Historical Sync") for t in titles))


if __name__ == "__main__":
    unittest.main()
