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
            fw = evaluate_redaction("HR Review", "Performance calibration and severance options.", time_label="2:00 PM")
            self.assertTrue(fw["blocked"])
            self.assertIn("hr_personnel", fw["categories"])


if __name__ == "__main__":
    unittest.main()
