# Contributing to Advanced Context Infrastructure

Thank you for helping improve ACI.

## Before opening a change

- Use fictional or synthetic examples only.
- Do not include credentials, private links, personal context vaults, raw agent transcripts, or employer-internal information.
- Keep the framework agent- and vendor-agnostic.
- Preserve the local-first trust boundary: scheduled scouts are read-only, canonical changes are human-gated, and deterministic mechanisms cannot modify themselves during the workflow they govern.

## Development setup

ACI is primarily Markdown, YAML, JSON Schema, synthetic fixtures, and one Python standard-library utility. Python 3.10 or newer is recommended for local checks.

## Validate a change

```bash
# Check JSON fixtures and schemas
python3 -m json.tool templates/packet.schema.json >/dev/null
python3 -m json.tool templates/financial-health-packet.json >/dev/null

# Check Python syntax
python3 -m py_compile tools/vault_map.py

# Check whitespace errors
git diff --check
```

Also verify that local Markdown links resolve and that no private or identifying content was introduced.

## Pull requests

1. Describe the problem and intended outcome.
2. Keep the change narrowly scoped.
3. Include tests or validation evidence where applicable.
4. Explain any change to a trust boundary, schema, deterministic mechanism, or safety invariant.
5. Be prepared to revise examples so they remain generic and publicly reusable.

Contributions are accepted under the repository's Apache License 2.0 and governance policy.
