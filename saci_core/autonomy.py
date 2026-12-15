"""Clean-room Earned Autonomy Promotion & Auto-Demotion State Machine (SACI v4.0).

Enforces measured promotion gates per workflow lane:
- Stage 1 (Shadow Staging): Default for every lane.
- Stage 2 (One-Click Approve-to-Dispatch): Unlocks per lane only after >= 10 consecutive
  trained drafts with < 15% average edit rate and 0 recorded escapes.
- Stage 3 (Bounded Autonomous Handling): Unlocks only for reversible lanes after >= 14 days
  and 0 recorded escapes.
- Stage 4 (Permanent Human Trigger): External vendor comms, executive escalations, HR/personnel,
  legal/regulatory, and confidential strategy never unlock past Stage 1.
- Auto-Demotion: A single recorded escape immediately demotes any lane back to Stage 1.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any, Dict, List

PERMANENT_STAGE4_LANES = {
    "external_vendor",
    "executive_escalation",
    "hr_personnel",
    "legal_regulatory",
    "confidential_strategy",
}

REVERSIBLE_STAGE3_LANES = {
    "intake_routing",
    "access_request",
    "factual_lookup",
}

DEFAULT_LANES = [
    "proactive_meeting_briefs",
    "internal_peer_replies",
    "intake_routing",
    "access_request",
    "factual_lookup",
    "external_vendor",
    "executive_escalation",
    "hr_personnel",
    "legal_regulatory",
    "confidential_strategy",
]

STAGE2_MIN_DRAFTS = 10
STAGE2_MAX_EDIT_RATE = 15.0
STAGE3_MIN_DAYS = 14


def _state_path(vault_dir: str) -> Path:
    d = Path(os.path.expanduser(vault_dir))
    d.mkdir(parents=True, mode=0o700, exist_ok=True)
    return d / "autonomy_state.json"


def _load_state(vault_dir: str) -> Dict[str, Any]:
    p = _state_path(vault_dir)
    if not p.is_file():
        return {"escapes": []}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"escapes": []}


def _save_state(vault_dir: str, state: Dict[str, Any]) -> None:
    p = _state_path(vault_dir)
    p.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(str(p), 0o600)


def record_escape(vault_dir: str, lane: str, reason: str) -> Dict[str, Any]:
    """Record a policy or factual escape and immediately demote the lane back to Stage 1."""
    st = _load_state(vault_dir)
    entry = {
        "ts": dt.datetime.now().isoformat(timespec="seconds"),
        "lane": lane,
        "reason": reason,
        "action": "auto_demoted_to_stage_1",
    }
    st.setdefault("escapes", []).append(entry)
    _save_state(vault_dir, st)
    return entry


def evaluate_autonomy(vault_dir: str) -> Dict[str, Any]:
    """Evaluate all workflow lanes against Stage 1-4 promotion gates from judgment_model.jsonl."""
    st = _load_state(vault_dir)
    escapes = st.get("escapes") or []
    escapes_by_lane: Dict[str, int] = {}
    for e in escapes:
        ln = str(e.get("lane") or "")
        escapes_by_lane[ln] = escapes_by_lane.get(ln, 0) + 1

    jm_path = Path(os.path.expanduser(vault_dir)) / "judgment_model.jsonl"
    rates_by_lane: Dict[str, List[float]] = {}
    if jm_path.is_file():
        for line in jm_path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            lane = str(row.get("lane") or "internal_peer_replies")
            rate = (row.get("diff") or {}).get("edit_rate_pct")
            if rate is not None:
                rates_by_lane.setdefault(lane, []).append(float(rate))

    lanes_out: List[Dict[str, Any]] = []
    for lane in DEFAULT_LANES:
        esc = escapes_by_lane.get(lane, 0)
        rates = rates_by_lane.get(lane, [])
        window_rates = rates[-STAGE2_MIN_DRAFTS:] if rates else []
        avg_edit = round(sum(window_rates) / len(window_rates), 1) if window_rates else None

        if lane in PERMANENT_STAGE4_LANES:
            lanes_out.append({
                "lane": lane,
                "current_stage": "Stage 1 (Shadow Staging)",
                "max_allowed_stage": "Stage 1 (Permanent Human Trigger)",
                "eligible_for_promotion": False,
                "trained_drafts": len(rates),
                "avg_edit_rate_pct": avg_edit,
                "escapes": esc,
                "gate_note": "Permanent human approval required by policy; never auto-sends.",
            })
            continue

        stage2_met = (
            len(window_rates) >= STAGE2_MIN_DRAFTS
            and avg_edit is not None
            and avg_edit < STAGE2_MAX_EDIT_RATE
            and esc == 0
        )
        max_stage = (
            "Stage 3 (Bounded Autonomous)"
            if lane in REVERSIBLE_STAGE3_LANES
            else "Stage 2 (One-Click Approve)"
        )
        if esc > 0:
            eligible = False
            note = f"Auto-demoted to Stage 1 due to {esc} recorded escape(s)."
        elif stage2_met:
            eligible = True
            note = (
                f"Meets Stage 2 gate ({len(rates)}/{STAGE2_MIN_DRAFTS} drafts, "
                f"{avg_edit}% < {STAGE2_MAX_EDIT_RATE}%, 0 escapes) — awaiting explicit human promotion."
            )
        else:
            eligible = False
            note = (
                f"Collecting evidence ({len(rates)}/{STAGE2_MIN_DRAFTS} drafts; "
                f"target < {STAGE2_MAX_EDIT_RATE}% edit rate, 0 escapes)."
            )

        lanes_out.append({
            "lane": lane,
            "current_stage": "Stage 1 (Shadow Staging)",
            "max_allowed_stage": max_stage,
            "eligible_for_promotion": eligible,
            "trained_drafts": len(rates),
            "avg_edit_rate_pct": avg_edit,
            "escapes": esc,
            "gate_note": note,
        })

    return {
        "evaluated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "stage2_min_drafts": STAGE2_MIN_DRAFTS,
        "stage3_min_days": STAGE3_MIN_DAYS,
        "total_escapes": len(escapes),
        "lanes": lanes_out,
    }
