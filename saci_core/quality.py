"""Clean-room 3-Gate Quality Stack & Configurable Redaction Firewall for Public SACI."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

DOLLAR_RE = re.compile(r"\$\d+(?:\.\d+)?[MKmk]?\b")
DEFAULT_REDACT_PATTERNS = {
    "hr_personnel": [
        r"performance\s+calibration",
        r"\btermination\b",
        r"\bseverance\b",
        r"\bpip\b",
        r"compensation\s+band",
    ],
    "legal_privilege": [
        r"attorney[- ]client\s+privileged",
        r"legal\s+hold",
    ],
    "secrets_pii": [
        r"\b\d{3}-\d{2}-\d{4}\b",
        r"sk-[A-Za-z0-9]{20,}",
        r"ghp_[A-Za-z0-9]{20,}",
    ],
}


def evaluate_redaction(
    title: str,
    text: str,
    patterns: Optional[Dict[str, List[str]]] = None,
    time_label: str = "",
) -> Dict[str, Any]:
    rules = patterns if patterns is not None else DEFAULT_REDACT_PATTERNS
    haystack = f"{title}\n{text}"
    matched: List[str] = []
    for cat, pats in rules.items():
        for p in pats:
            if re.search(p, haystack, re.I):
                matched.append(cat)
                break
    blocked = bool(matched)
    safe_title = title.strip()[:60] if title else "Scheduled Sync"
    for pats in rules.values():
        if any(re.search(p, safe_title, re.I) for p in pats):
            safe_title = "Confidential Sync"
            break
    pointer = f"🔒 Local-only brief ready in vault for {time_label or 'upcoming'} {safe_title}".strip()
    return {
        "blocked": blocked,
        "categories": matched,
        "safe_pointer": pointer if blocked else None,
    }


def run_quality_gates(draft: str, dossier: Dict[str, Any]) -> Dict[str, Any]:
    # Gate 1: Context completeness
    ev_cnt = int(dossier.get("evidence_count") or 0)
    g1 = {"gate": "Gate 1: Completeness", "status": "PASS" if ev_cnt > 0 else "WARN", "evidence_count": ev_cnt}

    # Gate 2: Evidence grounding (every cited dollar figure must appear in retrieved evidence)
    corpus = " ".join(f"{it.get('title', '')} {it.get('snippet', '')}" for it in (dossier.get("items") or [])).lower()
    dollars = set(d.lower() for d in DOLLAR_RE.findall(draft or ""))
    ungrounded = sorted(d for d in dollars if d not in corpus)
    g2 = {"gate": "Gate 2: Evidence", "status": "PASS" if not ungrounded else "WARN", "ungrounded_dollars": ungrounded}

    # Gate 3: Basic clarity & voice check (STE-50 sentence length + no banned filler)
    sentences = [s.strip() for s in re.split(r"[.!?]+", draft or "") if s.strip()]
    long_sents = [s[:60] for s in sentences if len(s.split()) > 28]
    filler = [p for p in ("hope this finds you well", "let me know if you have any questions", "i'm thrilled") if p in (draft or "").lower()]
    g3_status = "FAIL" if filler else ("WARN" if long_sents else "PASS")
    g3 = {"gate": "Gate 3: Clarity/Voice", "status": g3_status, "long_sentences": len(long_sents), "filler_hits": filler}

    statuses = [g1["status"], g2["status"], g3["status"]]
    overall = "FAIL" if "FAIL" in statuses else ("WARN" if "WARN" in statuses else "PASS")
    return {"overall": overall, "gates": [g1, g2, g3]}
