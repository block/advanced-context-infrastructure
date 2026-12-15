"""Universal Protocol Adapters for Public SACI (Zero Vendor Lock-In).

1. `FolderSourceAdapter`: Recursively ingests Markdown, text, CSV, JSON, and meeting
   transcripts from any local folder or Obsidian vault into SQLite FTS5 with mtime watermarks.
2. `IcsCalendarAdapter`: Pure-stdlib RFC-5545 `.ics` calendar parser supporting any
   Google Calendar, Apple Calendar, Outlook, or Fastmail ICS export/feed.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from .store import LocalContextStore

TEXT_EXTS = {".md", ".txt", ".csv", ".json", ".rst", ".log"}
OOXML_EXTS = {".docx", ".xlsx", ".pptx"}
SUPPORTED_EXTS = TEXT_EXTS | OOXML_EXTS
MAX_FILE_BYTES = 2_000_000


def extract_ooxml_text(raw_bytes: bytes, suffix: str) -> str:
    """Pure-stdlib text extraction for .docx, .xlsx, and .pptx files."""
    if not raw_bytes:
        return ""
    ext = suffix.lower()
    try:
        texts: List[str] = []
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = zf.namelist()
            if ext == ".docx" and "word/document.xml" in names:
                root = ET.fromstring(zf.read("word/document.xml"))
                for p_el in root.iter():
                    if p_el.tag.endswith("}p"):
                        line = "".join(t.text for t in p_el.iter() if t.tag.endswith("}t") and t.text).strip()
                        if line:
                            texts.append(line)
            elif ext == ".xlsx" and "xl/sharedStrings.xml" in names:
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.iter():
                    if si.tag.endswith("}si"):
                        line = "".join(t.text for t in si.iter() if t.tag.endswith("}t") and t.text).strip()
                        if line:
                            texts.append(line)
            elif ext == ".pptx":
                slide_files = sorted(n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n))
                for sf in slide_files:
                    root = ET.fromstring(zf.read(sf))
                    chunks = [t.text.strip() for t in root.iter() if t.tag.endswith("}t") and t.text and t.text.strip()]
                    if chunks:
                        texts.append(" ".join(chunks))
        return "\n".join(texts).strip()
    except (zipfile.BadZipFile, ET.ParseError, KeyError):
        return ""


class FolderSourceAdapter:
    def __init__(self, folder_path: str, source_label: str = "local_folder") -> None:
        self.folder = Path(os.path.expanduser(folder_path))
        self.source_label = source_label

    def ingest(self, store: LocalContextStore) -> Dict[str, int]:
        if not self.folder.exists():
            return {"scanned": 0, "upserted": 0, "deleted": 0, "skipped_oversize": 0}
        folder_resolved = str(self.folder.resolve())
        conn = store.connect()
        scanned = upserted = deleted = skipped_oversize = 0
        active_ids = set()
        try:
            for fp in sorted(self.folder.rglob("*")):
                if not fp.is_file() or any(part.startswith(".") for part in fp.parts):
                    continue
                if fp.suffix.lower() not in SUPPORTED_EXTS:
                    continue
                scanned += 1
                item_id = f"folder:{hashlib.sha1(str(fp).encode()).hexdigest()[:16]}"
                if fp.stat().st_size > MAX_FILE_BYTES:
                    skipped_oversize += 1
                    active_ids.add(item_id)
                    continue
                if fp.suffix.lower() in OOXML_EXTS:
                    body = extract_ooxml_text(fp.read_bytes(), fp.suffix)
                else:
                    body = fp.read_text(encoding="utf-8", errors="ignore").strip()
                if not body:
                    # Cleared/empty notes must be pruned from both `items` and `items_fts`
                    if store.delete_item(conn, item_id):
                        deleted += 1
                    continue
                active_ids.add(item_id)
                rel = str(fp.relative_to(self.folder))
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
                    metadata_json=json.dumps({"folder": folder_resolved, "path": str(fp), "relpath": rel}),
                )
                if changed:
                    upserted += 1

            # Prune notes deleted from disk within this folder since the last ingest
            existing_rows = conn.execute(
                "SELECT id, metadata_json FROM items WHERE source=? AND id LIKE 'folder:%'",
                (self.source_label,),
            ).fetchall()
            for row in existing_rows:
                rid = str(row["id"])
                if rid in active_ids:
                    continue
                try:
                    meta = json.loads(row["metadata_json"] or "{}")
                except ValueError:
                    meta = {}
                rec_folder = str(meta.get("folder") or "")
                rec_path = str(meta.get("path") or "")
                belongs = (rec_folder == folder_resolved) or (
                    bool(rec_path) and (
                        str(Path(rec_path).resolve()).startswith(folder_resolved + os.sep)
                        or rec_path.startswith(str(self.folder) + os.sep)
                    )
                )
                if belongs and store.delete_item(conn, rid):
                    deleted += 1
            conn.commit()
        finally:
            conn.close()
        return {"scanned": scanned, "upserted": upserted, "deleted": deleted, "skipped_oversize": skipped_oversize}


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
        raw_clean = raw.strip()
        is_utc = raw_clean.endswith("Z")
        s = raw_clean[:-1] if is_utc else raw_clean
        m = re.match(r"^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})$", s)
        if m:
            suffix = "Z" if is_utc else ""
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}:{m.group(5)}:{m.group(6)}{suffix}"
        m2 = re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
        if m2:
            return f"{m2.group(1)}-{m2.group(2)}-{m2.group(3)}"
        return raw_clean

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
