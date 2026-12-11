#!/usr/bin/env python3
"""CI Sanitization Gate for Public SACI (ACI v4.0).

Fails non-zero if ANY internal corporate domain, internal tool name, proprietary
vendor/project identifier, personal handle, or credential pattern appears anywhere
in the public repository.
"""
from __future__ import annotations

import base64
import os
import re
import sys
from pathlib import Path

# Encode sensitive probe literals so this scanner script never triggers itself.
_FORBIDDEN_B64 = [
    "c3Fwcm9kLmNv",            # internal prod domain
    "YmxvY2tjZWxs",            # internal static host
    "YnVpbGRlcmxhYi54eXo=",    # internal app host
    "c3F1YXJldXAuY29t",        # corporate email domain
    "YWFyb25ibA==",            # personal corporate handle
    "YmFzaG9uZGE=",            # personal handle
    "Y29uY2VudHJpeA==",        # vendor name
    "c3V0aGVybGFuZA==",        # vendor name
    "YW1scnM=",                # vendor name
    "Z3VpZGVob3VzZQ==",        # vendor name
    "Z29vc2Vk",                # internal daemon
    "YnV6ei5ibG9jaw==",        # internal relay
    "YnR3L3N0YXRlLmpzb24=",    # internal app path
    "c3EgYWdlbnQtdG9vbHM=",    # internal cli
]

FORBIDDEN_PATTERNS = [
    re.compile(re.escape(base64.b64decode(b).decode("utf-8")), re.I)
    for b in _FORBIDDEN_B64
] + [
    re.compile(r"gh[po]_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
]


OSPO_GOVERNANCE_ALLOWLIST = {"CODEOWNERS", ".github/ISSUE_TEMPLATE/bug-report.md", ".github/ISSUE_TEMPLATE/feature-request.md"}


def scan_repo(root: Path) -> list:
    hits = []
    for fp in sorted(root.rglob("*")):
        if not fp.is_file() or ".git" in fp.parts or "__pycache__" in fp.parts:
            continue
        rel = str(fp.relative_to(root))
        if fp.name == "sanitize_check.py" or rel in OSPO_GOVERNANCE_ALLOWLIST:
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for ln_no, line in enumerate(text.splitlines(), 1):
            for pat in FORBIDDEN_PATTERNS:
                if pat.search(line):
                    hits.append(f"{fp.relative_to(root)}:{ln_no}: matched forbidden pattern")
    return hits


def main() -> int:
    root = Path(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    hits = scan_repo(root)
    if hits:
        print(f"SANITIZATION FAILED ({len(hits)} finding(s)):")
        for h in hits[:30]:
            print("  -", h)
        return 1
    print("SANITIZATION PASSED: 0 internal references, vendor names, or secrets found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
