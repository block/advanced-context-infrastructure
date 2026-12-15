"""Clean-room Public SACI CLI (`./bin/saci <command>`)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import List, Optional

from .adapters import FolderSourceAdapter, IcsCalendarAdapter
from .assess import render_scorecard_text, run_assessment
from .autonomy import evaluate_autonomy, record_escape
from .dossier import build_dossier
from .quality import evaluate_redaction, run_quality_gates
from .store import LocalContextStore

NON_MEETING_TITLE_RE = re.compile(
    r"^(?:dns|busy\b|focus\b|hold\b|ooo\b|pto\b|lunch\b|walk\b|coffee\b|commute\b|workout\b|gym\b|no meeting day)"
    r"|\b(?:walk around the block|walk break|coffee break|focus time|out of office|do not schedule|no meeting day|travel time|dentist|doctor appointment|haircut)\b",
    re.I,
)


def is_actionable_event(title: str) -> bool:
    s = str(title or "").strip()
    if not s:
        return False
    if re.match(r"^(?:canceled|cancelled)\s*:", s, re.I):
        return False
    if NON_MEETING_TITLE_RE.search(s):
        return False
    return True


def cmd_assess(home_dir: Optional[str], write_config: str, as_json: bool) -> int:
    res = run_assessment(home_dir=home_dir)
    if write_config:
        p = Path(os.path.expanduser(write_config))
        p.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        p.write_text(json.dumps(res["starter_config"], indent=2) + "\n", encoding="utf-8")
        os.chmod(str(p), 0o600)
    if as_json:
        print(json.dumps(res, indent=2))
    else:
        print(render_scorecard_text(res))
        if write_config:
            print(f"\nStarter config written (delivery_policy=disabled): {write_config}")
    return 0


def cmd_init(vault_dir: str, owner: str) -> int:
    store = LocalContextStore(vault_dir)
    conn = store.connect()
    conn.close()
    v = Path(store.vault_dir)
    today = dt.date.today().isoformat()
    created = []
    templates = {
        "source_of_truth.md": f"# {owner} — Source of Truth\n\n**Created:** {today} via SACI v4.0\n\n## Active Priorities\n- [Add top priorities]\n",
        "persona.md": f"# {owner} — Communication Voice\n\n1. State facts, numbers, and owners clearly.\n2. Keep sentences short and active (<= 25 words).\n3. Never auto-send external messages without explicit approval.\n",
        "IMPOSSIBLE.md": f"# IMPOSSIBLE.md — Capability & Context Ceilings\n\nLog every source gap or task your agent fails today with its failing test, and re-run quarterly.\n",
    }
    for name, body in templates.items():
        fp = v / name
        if not fp.exists():
            fp.write_text(body, encoding="utf-8")
            os.chmod(str(fp), 0o600)
            created.append(str(fp))
    print(json.dumps({"ok": True, "vault_dir": str(v), "db_path": store.db_path, "created": created}, indent=2))
    return 0


def cmd_ingest(vault_dir: str, folders: List[str], ics_files: List[str]) -> int:
    store = LocalContextStore(vault_dir)
    report = {"folders": {}, "ics": {}}
    for f in folders:
        report["folders"][f] = FolderSourceAdapter(f).ingest(store)
    for ics in ics_files:
        report["ics"][ics] = IcsCalendarAdapter(ics).ingest(store)
    print(json.dumps(report, indent=2))
    return 0


def cmd_dossier(vault_dir: str, topic: str, people: List[str]) -> int:
    store = LocalContextStore(vault_dir)
    d = build_dossier(store, topic=topic, people=people)
    print(json.dumps(d, indent=2))
    return 0


def _parse_event_dt(ts_str: str) -> Optional[dt.datetime]:
    s = str(ts_str or "").strip()
    if not s:
        return None
    try:
        parsed = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return parsed.astimezone() if parsed.tzinfo is not None else parsed.astimezone()
    except ValueError:
        pass
    try:
        d = dt.date.fromisoformat(s[:10])
        return dt.datetime(d.year, d.month, d.day, 23, 59, 59).astimezone()
    except ValueError:
        return None


def cmd_brief(
    vault_dir: str,
    topic: Optional[str],
    dry_run: bool,
    include_past: bool = False,
    now_dt: Optional[dt.datetime] = None,
) -> int:
    store = LocalContextStore(vault_dir)
    conn = store.connect(read_only=True)
    events = []
    ref_now = now_dt.astimezone() if (now_dt and now_dt.tzinfo) else (now_dt or dt.datetime.now().astimezone())
    if ref_now.tzinfo is None:
        ref_now = ref_now.astimezone()
    try:
        if topic:
            events = [{"title": topic, "ts": "upcoming"}]
        else:
            rows = conn.execute("SELECT title, ts, metadata_json FROM items WHERE kind='event' ORDER BY ts ASC").fetchall()
            upcoming = []
            for r in rows:
                if not is_actionable_event(r["title"]):
                    continue
                ev_dt = _parse_event_dt(r["ts"])
                if not include_past and ev_dt is not None and ev_dt < ref_now:
                    continue
                upcoming.append((ev_dt or ref_now, {"title": r["title"], "ts": r["ts"]}))
            upcoming.sort(key=lambda pair: pair[0])
            events = [ev for _, ev in upcoming[:10]]
    finally:
        conn.close()

    outputs = []
    for ev in events:
        d = build_dossier(store, topic=ev["title"])
        lines = [f"SACI Brief — {ev['ts']}: {ev['title']}"]
        for it in d["items"][:3]:
            lines.append(f"- [{it['kind']}] {it['title']}: {it['snippet'][:140]}")
        for c in d["contradictions"]:
            lines.append(f"- [DRIFT] {c['summary']}")
        if not d["items"]:
            lines.append("- Blind spot: no local evidence matched yet. Run `saci ingest` first.")
        draft = "\n".join(lines)
        gates = run_quality_gates(draft, d)
        dossier_ctx = "\n".join(f"{it.get('title', '')} {it.get('snippet', '')}" for it in (d.get("items") or [])[:8])
        fw = evaluate_redaction(ev["title"], f"{draft}\n{dossier_ctx}", time_label=ev["ts"])
        final = fw["safe_pointer"] if fw["blocked"] else draft
        outputs.append({"title": ev["title"], "ts": ev["ts"], "redacted": fw["blocked"], "gate": gates["overall"], "dry_run": dry_run, "message": final})
    print(json.dumps(outputs, indent=2, ensure_ascii=False))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="saci", description="SACI (ACI v4.0) — Public Clean-Room Context Engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("assess", help="Run 3-tier External Intake Assessment Wizard")
    pa.add_argument("--home-dir", default=None)
    pa.add_argument("--write-config", default="")
    pa.add_argument("--json", action="store_true")

    pi = sub.add_parser("init", help="Initialize a local private vault (chmod 700)")
    pi.add_argument("--vault", default="~/my_saci_vault")
    pi.add_argument("--owner", required=True)

    ping = sub.add_parser("ingest", help="Ingest local folders and .ics calendar files into SQLite FTS5")
    ping.add_argument("--vault", default="~/my_saci_vault")
    ping.add_argument("--folder", action="append", default=[])
    ping.add_argument("--ics", action="append", default=[])

    pd = sub.add_parser("dossier", help="Build hybrid Context Dossier + Contradictions")
    pd.add_argument("--vault", default="~/my_saci_vault")
    pd.add_argument("--topic", required=True)
    pd.add_argument("--person", action="append", default=[])

    pb = sub.add_parser("brief", help="Generate proactive meeting briefs with Redaction Firewall + 3-Gate Quality")
    pb.add_argument("--vault", default="~/my_saci_vault")
    pb.add_argument("--topic", default=None)
    pb.add_argument("--include-past", action="store_true", default=False)
    pb.add_argument("--dry-run", action="store_true", default=True)

    paut = sub.add_parser("autonomy", help="Evaluate Stage 1-4 earned autonomy gates (10-draft Stage 2 window)")
    paut.add_argument("--vault", default="~/my_saci_vault")
    paut.add_argument("--record-escape-lane", default="")
    paut.add_argument("--record-escape-reason", default="")

    args = parser.parse_args(argv)
    if args.cmd == "assess":
        return cmd_assess(args.home_dir, args.write_config, args.json)
    if args.cmd == "init":
        return cmd_init(args.vault, args.owner)
    if args.cmd == "ingest":
        return cmd_ingest(args.vault, args.folder, args.ics)
    if args.cmd == "dossier":
        return cmd_dossier(args.vault, args.topic, args.person)
    if args.cmd == "brief":
        return cmd_brief(args.vault, args.topic, args.dry_run, include_past=args.include_past)
    if args.cmd == "autonomy":
        if args.record_escape_lane:
            res = record_escape(args.vault, args.record_escape_lane, args.record_escape_reason or "policy escape")
            print(json.dumps(res, indent=2, ensure_ascii=False))
            return 0
        print(json.dumps(evaluate_autonomy(args.vault), indent=2, ensure_ascii=False))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
