"""Universal Protocol Adapters for Public SACI (Zero Vendor Lock-In).

1. `FolderSourceAdapter`: Recursively ingests Markdown, text, CSV, JSON, and meeting
   transcripts from any local folder or Obsidian vault into SQLite FTS5 with mtime watermarks.
2. `IcsCalendarAdapter`: Pure-stdlib RFC-5545 `.ics` calendar parser supporting any
   Google Calendar, Apple Calendar, Outlook, or Fastmail ICS export/feed.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List

from .store import LocalContextStore

TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".rst", ".log"}
MAX_FILE_BYTES = 2_000_000


class FolderSourceAdapter:
    def __init__(self, folder_path: str, source_label: str = "local_folder") -> None:
        self.folder = Path(os.path.expanduser(folder_path))
        self.source_label = source_label

    def ingest(self, store: LocalContextStore) -> Dict[str, int]:
        if not self.folder.exists():
            return {"scanned": 0, "upserted": 0, "skipped_oversize": 0}
        conn = store.connect()
        scanned = upserted = skipped_oversize = 0
        try:
            for fp in sorted(self.folder.rglob("*")):
                if not fp.is_file() or any(part.startswith(".") for part in fp.parts):
                    continue
                if fp.suffix.lower() not in TEXT_EXTS:
                    continue
                scanned += 1
                if fp.stat().st_size > MAX_FILE_BYTES:
                    skipped_oversize += 1
                    continue
                body = fp.read_text(encoding="utf-8", errors="ignore").strip()
                if not body:
                    continue
                rel = str(fp.relative_to(self.folder))
                item_id = f"folder:{hashlib.sha1(str(fp).encode()).hexdigest()[:16]}"
                mtime_iso = dt.datetime.fromtimestamp(fp.stat().st_mtime).isoformat(timespec="seconds")
                kind = "transcript" if "transcript" in rel.lower() or "meeting" in rel.lower() else "note"
                title = fp.stem
                for ln in body.splitlines():
                    if ln.strip().startswith("# "):
                        title = ln.strip()[2:].strip()[:120]
                        break
                changed = store.upsert_item(
                    conn,
                    item_id=item_id,
                    kind=kind,
                    source=self.source_label,
                    title=title,
                    author="local",
                    ts=mtime_iso,
                    body=body[:200_000],
                    metadata_json=json.dumps({"path": str(fp), "relpath": rel}),
                )
                if changed:
                    upserted += 1
            conn.commit()
        finally:
            conn.close()
        return {"scanned": scanned, "upserted": upserted, "skipped_oversize": skipped_oversize}


class IcsCalendarAdapter:
    """Pure-stdlib RFC-5545 .ics parser for vendor-agnostic meeting discovery."""

    def __init__(self, ics_path: str) -> None:
        self.ics_path = Path(os.path.expanduser(ics_path))

    def parse_events(self) -> List[Dict[str, Any]]:
        if not self.ics_path.is_file():
            return []
        raw_lines = self.ics_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        # Unfold RFC-5545 continuation lines (leading space or tab)
        lines: List[str] = []
        for ln in raw_lines:
            if ln.startswith((" ", "\t")) and lines:
                lines[-1] += ln[1:]
            else:
                lines.append(ln)

        events: List[Dict[str, Any]] = []
        cur: Dict[str, Any] = {}
        in_ev = False
        for ln in lines:
            if ln == "BEGIN:VEVENT":
                in_ev = True
                cur = {"attendees": []}
                continue
            if ln == "END:VEVENT":
                in_ev = False
                if cur.get("summary"):
                    events.append(cur)
                continue
            if not in_ev or ":" not in ln:
                continue
            prop, val = ln.split(":", 1)
            key = prop.split(";", 1)[0].upper()
            val = val.replace("\\n", "\n").replace("\\,", ",").strip()
            if key == "UID":
                cur["id"] = val
            elif key == "SUMMARY":
                cur["summary"] = val
            elif key == "DESCRIPTION":
                cur["description"] = val
            elif key == "DTSTART":
                cur["start_time"] = self._norm_ics_dt(val)
            elif key == "DTEND":
                cur["end_time"] = self._norm_ics_dt(val)
            elif key == "ATTENDEE":
                m = re.search(r"mailto:([^\s;]+)", val, re.I)
                if m:
                    cur["attendees"].append(m.group(1).strip())
            elif key == "ORGANIZER":
                m = re.search(r"mailto:([^\s;]+)", val, re.I)
                if m:
                    cur["organizer_email"] = m.group(1).strip()
        return events

    @staticmethod
    def _norm_ics_dt(raw: str) -> str:
        s = raw.strip().rstrip("Z")
        m = re.match(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})$", s)
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}:{m.group(5)}:{m.group(6)}"
        m2 = re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
        if m2:
            return f"{m2.group(1)}-{m2.group(2)}-{m2.group(3)}"
        return raw

    def ingest(self, store: LocalContextStore) -> Dict[str, int]:
        events = self.parse_events()
        conn = store.connect()
        upserted = 0
        try:
            for ev in events:
                eid = f"ics:{ev.get('id') or hashlib.sha1((ev.get('summary','') + ev.get('start_time','')).encode()).hexdigest()[:16]}"
                body = f"Start: {ev.get('start_time', '')}\nAttendees: {', '.join(ev.get('attendees') or [])}\n\n{ev.get('description', '')}".strip()
                if store.upsert_item(
                    conn,
                    item_id=eid,
                    kind="event",
                    source="ics_calendar",
                    title=ev.get("summary", "Event"),
                    author=ev.get("organizer_email", "calendar"),
                    ts=ev.get("start_time", ""),
                    body=body,
                    metadata_json=json.dumps(ev, ensure_ascii=False),
                ):
                    upserted += 1
            conn.commit()
        finally:
            conn.close()
        return {"events_parsed": len(events), "upserted": upserted}
