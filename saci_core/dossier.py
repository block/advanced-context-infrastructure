"""Clean-room Hybrid Context Dossier & Contradiction Detector for Public SACI."""
from __future__ import annotations

import datetime as dt
import math
import re
from collections import Counter
from typing import Any, Dict, List, Sequence, Tuple

from .store import LocalContextStore

STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "into", "about", "what",
    "when", "where", "which", "your", "their", "have", "been", "will", "sync",
    "meeting", "weekly", "monthly", "review", "update", "prep", "team", "notes",
}

DOLLAR_RE = re.compile(r"\$(\d+(?:\.\d+)?)\s*([MKmk])\b")
HC_RE = re.compile(r"\b(\d{2,4}(?:,\d{3})?)\s*(?:heads?|fte|engineers?|agents?|people|seats?)\b", re.I)


def tokenize(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9_-]{1,}", (text or "").lower()) if t not in STOPWORDS]


def _cosine(a: Counter, b: Counter) -> float:
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    na = math.sqrt(sum(v * v for v in a.values()))
    nb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (na * nb) if na and nb else 0.0


def build_dossier(store: LocalContextStore, topic: str, people: Sequence[str] = (), limit: int = 10) -> Dict[str, Any]:
    terms = list(dict.fromkeys(tokenize(topic + " " + " ".join(people))))[:12]
    fts_q = " OR ".join(f'"{t}"' for t in terms)
    q_vec = Counter(terms)

    conn = store.connect(read_only=True)
    hits: List[Dict[str, Any]] = []
    try:
        if fts_q:
            rows = conn.execute(
                """
                SELECT i.id, i.kind, i.source, i.title, i.author, i.ts, i.body
                FROM items_fts
                JOIN items i ON i.rowid = items_fts.rowid
                WHERE items_fts MATCH ?
                LIMIT 40
                """,
                (fts_q,),
            ).fetchall()
            for r in rows:
                txt = f"{r['title'] or ''} {r['author'] or ''} {(r['body'] or '')[:1500]}"
                score = round(_cosine(q_vec, Counter(tokenize(txt))), 4)
                hits.append({
                    "id": r["id"],
                    "kind": r["kind"],
                    "source": r["source"],
                    "title": r["title"],
                    "author": r["author"],
                    "ts": r["ts"],
                    "score": score,
                    "snippet": re.sub(r"\s+", " ", r["body"] or "").strip()[:360],
                })
    finally:
        conn.close()

    hits.sort(key=lambda x: x["score"], reverse=True)
    top_hits = hits[:limit]
    contradictions = detect_contradictions(top_hits)

    return {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "topic": topic,
        "people": list(people),
        "evidence_count": len(top_hits),
        "items": top_hits,
        "contradictions": contradictions,
    }


def detect_contradictions(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    by_src: Dict[str, Tuple[float, str, str]] = {}
    for it in items:
        lbl = str(it.get("title") or it.get("id"))
        for num, unit in DOLLAR_RE.findall(it.get("snippet") or ""):
            val = float(num) * (1_000_000.0 if unit.upper() == "M" else 1_000.0)
            if val >= 100_000.0 and (lbl not in by_src or val > by_src[lbl][0]):
                by_src[lbl] = (val, f"${num}{unit.upper()}", str(it.get("ts") or "")[:10])
    if len(by_src) >= 2:
        ordered = sorted(by_src.items(), key=lambda kv: kv[1][0])
        lo_lbl, (lo_val, lo_raw, lo_dt) = ordered[0]
        hi_lbl, (hi_val, hi_raw, hi_dt) = ordered[-1]
        ratio = hi_val / lo_val if lo_val else 0.0
        if 1.2 <= ratio <= 5.0:
            findings.append({
                "type": "dollar_spread",
                "severity": "high" if ratio >= 1.5 else "medium",
                "summary": f"Dollar figures diverge across sources: {lo_raw} ({lo_lbl}, {lo_dt}) vs {hi_raw} ({hi_lbl}, {hi_dt}).",
                "low": {"value": lo_raw, "source": lo_lbl},
                "high": {"value": hi_raw, "source": hi_lbl},
            })
    return findings
