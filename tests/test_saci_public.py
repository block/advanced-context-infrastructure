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

    def test_v4_ga_placeholder_gate_non_meeting_filter_ooxml_and_autonomy(self):
        import io
        import zipfile
        from contextlib import redirect_stdout
        from saci_core import __version__
        from saci_core.autonomy import STAGE2_MIN_DRAFTS, evaluate_autonomy, record_escape
        from saci_core.cli import cmd_brief, is_actionable_event
        from saci_core.quality import find_unfilled_placeholders

        self.assertEqual(__version__, "4.0.0")

        # 1. Placeholder hard-FAIL gate (preserves markdown links & approval prefixes)
        g_bad = run_quality_gates("Status sits at [tier] pending [TBD] confirmation.", {"evidence_count": 2, "items": []})
        self.assertEqual(g_bad["overall"], "FAIL")
        self.assertEqual(find_unfilled_placeholders("See [report](https://example.com) and [Approval Action - Open]."), [])

        # 2. Non-meeting calendar filter drops personal/wellness blocks while keeping real syncs
        self.assertFalse(is_actionable_event("Walk Around the Block"))
        self.assertFalse(is_actionable_event("Focus Time"))
        self.assertFalse(is_actionable_event("Canceled: Q2 Review"))
        self.assertTrue(is_actionable_event("Q2 Architecture Review"))

        # 3. Pure-stdlib OOXML (.docx) folder ingestion into FTS5 + brief filtering
        with tempfile.TemporaryDirectory() as td:
            notes = Path(td) / "docs"
            notes.mkdir()
            docx_path = notes / "q2_brief.docx"
            with zipfile.ZipFile(docx_path, "w") as zf:
                zf.writestr(
                    "word/document.xml",
                    "<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
                    "<w:body><w:p><w:r><w:t>UniqueOoxmlToken launch budget is $4.5M.</w:t></w:r></w:p></w:body></w:document>",
                )
            vault_dir = Path(td) / "vault"
            store = LocalContextStore(str(vault_dir))
            ing = FolderSourceAdapter(str(notes)).ingest(store)
            self.assertEqual(ing["upserted"], 1)
            d = build_dossier(store, topic="UniqueOoxmlToken")
            self.assertEqual(d["evidence_count"], 1)

            ics = Path(td) / "cal.ics"
            ics.write_text(
                "BEGIN:VCALENDAR\n"
                "BEGIN:VEVENT\nUID:w1\nSUMMARY:Walk Around the Block\nDTSTART:20300615T160000Z\nEND:VEVENT\n"
                "BEGIN:VEVENT\nUID:m1\nSUMMARY:Q2 Launch Review\nDTSTART:20300615T170000Z\nEND:VEVENT\n"
                "END:VCALENDAR\n",
                encoding="utf-8",
            )
            IcsCalendarAdapter(str(ics)).ingest(store)
            buf = io.StringIO()
            with redirect_stdout(buf):
                cmd_brief(str(vault_dir), topic=None, dry_run=True)
            titles = [b["title"] for b in json.loads(buf.getvalue())]
            self.assertIn("Q2 Launch Review", titles)
            self.assertNotIn("Walk Around the Block", titles)

            # 4. Earned Autonomy 10-draft Stage 2 gate + immediate auto-demotion on escape
            self.assertEqual(STAGE2_MIN_DRAFTS, 10)
            jm = vault_dir / "judgment_model.jsonl"
            jm.write_text(
                "\n".join(json.dumps({"lane": "internal_peer_replies", "diff": {"edit_rate_pct": 7.5}}) for _ in range(10)) + "\n",
                encoding="utf-8",
            )
            ev1 = {l["lane"]: l for l in evaluate_autonomy(str(vault_dir))["lanes"]}
            self.assertTrue(ev1["internal_peer_replies"]["eligible_for_promotion"])
            self.assertFalse(ev1["external_vendor"]["eligible_for_promotion"])
            record_escape(str(vault_dir), "internal_peer_replies", "stale figure cited")
            ev2 = {l["lane"]: l for l in evaluate_autonomy(str(vault_dir))["lanes"]}
            self.assertFalse(ev2["internal_peer_replies"]["eligible_for_promotion"])
            self.assertEqual(ev2["internal_peer_replies"]["escapes"], 1)


if __name__ == "__main__":
    unittest.main()
