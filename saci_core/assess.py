"""External Intake Assessment Wizard (`saci assess`, SACI M4 Public Core).

Solves the core public adoption challenge: external users do not share one company's
internal tooling stack. Instead of maintaining dozens of brittle custom OAuth flows,
`saci assess` runs a strictly read-only 3-tier discovery pass on the user's workstation:

- Tier 1 (Existing User Auth): Scans configured MCP servers (Cursor, Claude Desktop,
  Goose, Codex), authenticated local CLIs (`gh`, `gcloud`, `linear`, `slack`, `aws`),
  and local knowledge/transcript paths (Obsidian vaults, Apple Notes/Mail, Documents).
- Tier 2 (Universal Protocol Adapters): Maps discovered sources onto SACI's built-in
  generic adapters (`McpManifestAdapter`, `FolderSourceAdapter`, `IcsCalendarAdapter`).
- Tier 3 (Context Coverage Scorecard): Outputs a clear table of `Auto-connected`,
  `One-step connect`, `Drop-in folder`, and `Declared blind spots`, and optionally
  generates a starter `saci.config.json` with `delivery_policy: disabled`.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_MCP_CONFIG_LOCATIONS = [
    ("cursor_global", "~/.cursor/mcp.json"),
    ("cursor_workspace", ".cursor/mcp.json"),
    ("claude_desktop_mac", "~/Library/Application Support/Claude/claude_desktop_config.json"),
    ("claude_desktop_linux", "~/.config/Claude/claude_desktop_config.json"),
    ("claude_code", "~/.claude.json"),
    ("goose_config", "~/.config/goose/config.yaml"),
    ("codex_config", "~/.codex/config.toml"),
]

EXTERNAL_CLIS = [
    ("gh", "GitHub CLI (PRs, issues, discussions)", "git_code"),
    ("gcloud", "Google Cloud CLI", "cloud_infra"),
    ("aws", "AWS CLI", "cloud_infra"),
    ("linear", "Linear CLI (issues and projects)", "issue_tracker"),
    ("slack", "Slack CLI", "messaging"),
    ("gws", "Google Workspace CLI (Drive, Gmail, Calendar)", "workspace"),
    ("obsidian", "Obsidian CLI", "notes"),
    ("himalaya", "IMAP/SMTP email CLI", "email"),
    ("icalBuddy", "macOS Calendar CLI", "calendar"),
]

LOCAL_KNOWLEDGE_HINTS = [
    ("obsidian_vaults", "~/Documents", ".obsidian", "Obsidian Markdown vault"),
    ("obsidian_home", "~", ".obsidian", "Obsidian Markdown vault"),
    ("apple_notes_db", "~/Library/Group Containers/group.com.apple.notes/NoteStore.sqlite", None, "Apple Notes (local database)"),
    ("documents_dir", "~/Documents", None, "Local Documents folder (PDFs, Markdown, transcripts)"),
    ("downloads_dir", "~/Downloads", None, "Local Downloads folder (drop-in exports)"),
]


def _scan_mcp_servers(home_dir: str, workspace_dir: str = "") -> List[Dict[str, Any]]:
    discovered: List[Dict[str, Any]] = []
    seen_names = set()
    for client_label, raw_path in DEFAULT_MCP_CONFIG_LOCATIONS:
        if raw_path.startswith("~/"):
            full = os.path.join(home_dir, raw_path[2:])
        elif raw_path.startswith(".") and workspace_dir:
            full = os.path.join(workspace_dir, raw_path)
        else:
            full = os.path.expanduser(raw_path)
        if not os.path.isfile(full):
            continue
        try:
            text = Path(full).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if full.endswith(".json"):
            try:
                data = json.loads(text)
            except ValueError:
                continue
            servers = data.get("mcpServers") or data.get("mcp_servers") or {}
            if isinstance(servers, dict):
                for sname, scfg in servers.items():
                    key = (client_label, sname)
                    if key in seen_names:
                        continue
                    seen_names.add(key)
                    stype = scfg.get("type", "stdio") if isinstance(scfg, dict) else "unknown"
                    discovered.append({
                        "client": client_label,
                        "server_name": str(sname),
                        "transport": str(stype),
                        "config_path": full,
                    })
        else:
            # Lightweight key detection for YAML/TOML MCP configs without extra deps
            for line in text.splitlines():
                s = line.strip()
                if s.startswith("[mcp_servers.") and s.endswith("]"):
                    sname = s[len("[mcp_servers.") : -1].strip('"\' ')
                    discovered.append({"client": client_label, "server_name": sname, "transport": "toml", "config_path": full})
    return discovered


def _scan_clis() -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []
    for bin_name, desc, domain in EXTERNAL_CLIS:
        path = shutil.which(bin_name)
        if path:
            found.append({"cli": bin_name, "domain": domain, "description": desc, "path": path})
    return found


def _scan_local_paths(home_dir: str) -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []
    # 1. Check Obsidian vaults (depth <= 2 under home/Documents)
    for base_rel in ("Documents", ""):
        base = Path(home_dir) / base_rel if base_rel else Path(home_dir)
        if not base.is_dir():
            continue
        try:
            for child in base.iterdir():
                if child.is_dir() and not child.name.startswith(".") and (child / ".obsidian").is_dir():
                    found.append({
                        "kind": "obsidian_vault",
                        "path": str(child),
                        "adapter": "FolderSourceAdapter",
                        "description": f"Obsidian vault ({child.name})",
                    })
        except OSError:
            continue
    # 2. Check standard local folders & Apple Notes presence (never reads private DB automatically)
    notes_db = Path(home_dir) / "Library/Group Containers/group.com.apple.notes/NoteStore.sqlite"
    if notes_db.exists():
        found.append({
            "kind": "apple_notes",
            "path": str(notes_db),
            "adapter": "one_step_export",
            "description": "Apple Notes detected (opt-in export recommended)",
        })
    for rel, desc in (("Documents", "Local Documents folder"), ("Desktop", "Local Desktop folder")):
        p = Path(home_dir) / rel
        if p.is_dir():
            found.append({
                "kind": "local_folder",
                "path": str(p),
                "adapter": "FolderSourceAdapter",
                "description": desc,
            })
    return found


def run_assessment(home_dir: Optional[str] = None, workspace_dir: str = "") -> Dict[str, Any]:
    """Run strictly read-only 3-tier intake discovery and build the Context Coverage Scorecard."""
    home = os.path.expanduser(home_dir or "~")
    mcps = _scan_mcp_servers(home, workspace_dir=workspace_dir)
    clis = _scan_clis()
    local_paths = _scan_local_paths(home)

    domains_seen = {c["domain"] for c in clis}
    mcp_blob = " ".join(m["server_name"].lower() for m in mcps)
    if any(k in mcp_blob for k in ("slack", "discord", "teams", "telegram")):
        domains_seen.add("messaging")
    if any(k in mcp_blob for k in ("gmail", "mail", "imap", "outlook")):
        domains_seen.add("email")
    if any(k in mcp_blob for k in ("calendar", "gcal", "caldav")):
        domains_seen.add("calendar")
    if any(k in mcp_blob for k in ("drive", "notion", "confluence", "docs")):
        domains_seen.add("documents")
    if any(k in mcp_blob for k in ("linear", "jira", "github", "asana")):
        domains_seen.add("issue_tracker")

    auto_connected: List[Dict[str, str]] = []
    one_step_connect: List[Dict[str, str]] = []
    drop_in_folder: List[Dict[str, str]] = []
    blind_spots: List[Dict[str, str]] = []

    for lp in local_paths:
        if lp["kind"] == "obsidian_vault":
            auto_connected.append({"source": lp["description"], "adapter": "FolderSourceAdapter", "path": lp["path"]})
        elif lp["kind"] == "local_folder":
            drop_in_folder.append({"source": lp["description"], "adapter": "FolderSourceAdapter", "path": lp["path"]})
        else:
            one_step_connect.append({"source": lp["description"], "adapter": lp["adapter"], "path": lp["path"]})

    for m in mcps:
        auto_connected.append({
            "source": f"MCP:{m['server_name']} ({m['client']})",
            "adapter": "McpManifestAdapter",
            "path": m["config_path"],
        })

    for c in clis:
        one_step_connect.append({
            "source": f"CLI:{c['cli']} ({c['description']})",
            "adapter": "CliAdapter",
            "path": c["path"],
        })

    # Declare honest blind spots for every core context domain not yet covered
    domain_remedies = {
        "calendar": ("No calendar MCP or CLI detected", "Export/subscribe to a read-only .ics feed via IcsCalendarAdapter or add a Calendar MCP server."),
        "email": ("No email MCP or IMAP CLI detected", "Connect an email MCP server or configure read-only IMAP / himalaya CLI."),
        "messaging": ("No team chat MCP or CLI detected", "Connect a Slack/Teams/Discord MCP server or export key threads to your drop-in folder."),
        "documents": ("No cloud docs MCP detected", "Connect a Drive/Notion/Confluence MCP server or sync docs locally into your vault folder."),
        "meetings": ("No automated meeting-transcript folder configured", "Point FolderSourceAdapter at a local meeting notes / transcripts folder."),
    }
    for dom, (gap, fix) in domain_remedies.items():
        if dom not in domains_seen:
            blind_spots.append({"domain": dom, "gap": gap, "recommended_action": fix})

    return {
        "assessed_at": dt.datetime.now().isoformat(timespec="seconds"),
        "home_dir": home,
        "summary": {
            "mcp_servers_found": len(mcps),
            "clis_found": len(clis),
            "local_sources_found": len(local_paths),
            "auto_connected_count": len(auto_connected),
            "one_step_count": len(one_step_connect),
            "drop_in_count": len(drop_in_folder),
            "declared_blind_spots_count": len(blind_spots),
        },
        "scorecard": {
            "auto_connected": auto_connected,
            "one_step_connect": one_step_connect,
            "drop_in_folder": drop_in_folder,
            "declared_blind_spots": blind_spots,
        },
        "starter_config": {
            "schema_version": 1,
            "delivery_policy": "disabled",
            "vault_dir": "~/my_saci_vault",
            "adapters": {
                "folders": [a["path"] for a in auto_connected if a["adapter"] == "FolderSourceAdapter"],
                "ics_files": [],
                "mcp_servers": [m["server_name"] for m in mcps],
            },
            "delivery": {
                "adapter": "local_file",
                "prefix": "🤖",
                "max_daily_posts": 25,
                "max_daily_runs": 80,
                "active_start_hour": 6,
                "active_end_hour": 22,
            },
        },
    }


def render_scorecard_text(assessment: Dict[str, Any]) -> str:
    sc = assessment["scorecard"]
    sm = assessment["summary"]
    lines = [
        "SACI External Intake Assessment — Context Coverage Scorecard",
        f"Assessed at: {assessment['assessed_at']}",
        f"Summary: {sm['auto_connected_count']} auto-connected · {sm['one_step_count']} one-step · "
        f"{sm['drop_in_count']} drop-in · {sm['declared_blind_spots_count']} declared blind spots",
        "",
    ]
    for label, key in (
        ("Auto-connected", "auto_connected"),
        ("One-step connect", "one_step_connect"),
        ("Drop-in folder", "drop_in_folder"),
    ):
        items = sc.get(key) or []
        lines.append(f"## {label} ({len(items)})")
        if not items:
            lines.append("  - (none)")
        for it in items[:12]:
            lines.append(f"  - {it['source']} [{it['adapter']}]")
        lines.append("")

    lines.append(f"## Declared Blind Spots ({len(sc.get('declared_blind_spots') or [])})")
    for bs in sc.get("declared_blind_spots") or []:
        lines.append(f"  - [{bs['domain']}] {bs['gap']} -> {bs['recommended_action']}")
    return "\n".join(lines).strip()
