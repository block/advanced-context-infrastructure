# Packet Contract — Immutable Inputs for Local Synthesis

A packet is a small, immutable JSON document produced by a read-only scout and
consumed by the local ACI synthesizer. Packets let scheduled collection stay
separate from the canonical vault: cloud or local collectors see narrow sources,
while only the local synthesis step sees routed vault context.

The machine-readable base contract is
[`templates/packet.schema.json`](../templates/packet.schema.json). The financial
example is
[`templates/financial-health-packet.json`](../templates/financial-health-packet.json).

## What a packet is—and is not

A packet is:

- a normalized set of minimum facts for one declared purpose;
- bounded to a reporting window;
- explicit about provenance aliases, freshness, and unavailable values;
- schema-validated and content-hashed; and
- accepted once into append-only storage.

A packet is not:

- a raw transcript or session capture;
- a full message, mailbox, document, attachment, or database export;
- a copy of the local vault;
- a prompt trace or chain-of-thought record;
- a place for credentials, private links, or hidden source identifiers; or
- a mutable cache that a retry overwrites.

## Required envelope

Every packet has the same top-level envelope.

| Field | Purpose |
|---|---|
| `schema_version` | Contract version used for validation |
| `packet_id` | Unique opaque packet key with no source identifier embedded |
| `packet_type` | Stable semantic type, such as `financial_health` |
| `produced_at` | UTC production timestamp |
| `scheduled_for` | Intended run timestamp used for idempotency |
| `producer` | Role and runtime class, never a person or credential identity |
| `run` | Idempotency key, attempt number, state, and reason codes |
| `reporting_period` | Declared start, end, as-of date, timezone, and closed-through date |
| `sources` | Allowlisted aliases and aggregate collection metadata |
| `data` | Packet-type payload with normalized facts only |
| `quality` | Validation result, omissions, redaction confirmation, unavailable paths |
| `integrity` | Digest algorithm, canonicalization rule, and digest |
| `supersedes_packet_id` | Optional reference used by a correcting packet |

Do not put provider record keys or resource URLs in `packet_id`. Opaque packet
keys prevent storage paths and logs from becoming a secondary source catalog.

## State and availability are different

`run.state` describes whether the packet as a whole can be consumed:

- `READY` — required content is present, valid, and current.
- `DEGRADED` — valid and useful, but one or more declared limitations exist.
- `BLOCKED` — required trust, period, source, or validation conditions failed.

A field or section has an availability value:

- `AVAILABLE` — the value is present and its as-of period is declared.
- `UNAVAILABLE` — no usable value is present, and `unavailable_reason` explains
  why.

Allowed unavailable reasons in the base schema are:

| Reason | Meaning |
|---|---|
| `NOT_PROVIDED` | The approved source does not expose the value |
| `NOT_CLOSED` | The reporting period is not closed under the configured calendar |
| `SOURCE_UNREACHABLE` | A transient read failed after bounded retries |
| `PERMISSION_DENIED` | Least-privilege access did not permit the read |
| `VALIDATION_FAILED` | A value was received but failed contract or policy checks |
| `STALE` | The newest value exceeds the configured freshness threshold |
| `NOT_APPLICABLE` | The field does not apply, by definition, to this packet |
| `REDACTED_BY_POLICY` | The value is intentionally withheld by a declared policy |

Never use zero, an empty string, an old value, or “unknown” as a substitute for
unavailable. A last-known value may be included only in a separate, clearly
labeled comparison object with its own timestamp; it cannot satisfy a required
current field.

## Immutability and correction

Packet acceptance is a one-way state transition:

```text
incoming → validate → accepted
                    ↘ quarantined
```

- `accepted/` is append-only.
- Validation never edits a packet.
- A duplicate idempotency key returns the existing terminal result.
- A byte-different packet with a used idempotency key is a conflict and is
  quarantined.
- A correction gets a new `packet_id`, `produced_at`, and digest, and sets
  `supersedes_packet_id` to the prior packet.
- Synthesis records exactly which packet IDs it used.

Historical packets and sealed briefs remain unchanged so an operator can
reconstruct what was known at seal time.

## Canonicalization and digest

The template uses `SHA-256` over the packet with the `integrity` member removed.
Serialize that object as UTF-8 JSON with object keys sorted lexicographically,
no insignificant whitespace, and native JSON encodings for strings, numbers,
booleans, arrays, objects, and null. Prefix the lowercase hexadecimal digest
with `sha256:`.

The digest detects accidental or unauthorized mutation; it does not establish
source truth. Schema, allowlist, freshness, and semantic validation are still
required.

## Validation pipeline

Run checks in this order and fail closed:

1. **Parse:** valid UTF-8 JSON with no duplicate keys.
2. **Schema:** validate against the pinned schema version.
3. **Policy:** reject forbidden fields, unapproved source aliases, oversized
   strings, excess records, and reporting windows outside job scope.
4. **Time:** verify timestamps, timezone, intended schedule, and freshness.
5. **Semantics:** apply packet-type invariants; for financial health, verify the
   three required period sections and arithmetic.
6. **Integrity:** recompute and compare the digest.
7. **Idempotency:** accept once or return the existing result.
8. **Promotion:** atomically move to append-only accepted storage or quarantine
   it with a content-free reason code.

Schema-valid does not mean policy-valid. The base schema permits packet-specific
objects under `data`; a packet-type validator must enforce the narrower payload.

## Data minimization rules

A source skill should emit the smallest useful representation. Examples:

| Source class | Emit | Do not emit |
|---|---|---|
| Calendar | Time range, generic event category, preparation flag | Full invite body, attendee directory, conferencing link |
| Communications | Topic summary, urgency, response state, source alias | Raw message body, full thread, attachment content |
| Project system | Generic work item label, status, due date, blocker category | Complete activity history or user directory |
| Financial summary | Period, metric key, numeric value, unit, close status | Transaction-level ledger or account identifiers |

If useful synthesis requires raw content, redesign the skill or perform that
step locally. Do not widen cloud collection to compensate for an underspecified
packet.

## Compatibility and evolution

- Pin consumers to a supported major schema version.
- Add optional fields in a minor version.
- Use a new major version for renamed fields, changed meanings, or stricter
  required data.
- Run old and new validators in shadow before promotion.
- Keep the prior validator and config available for rollback.
- Never reinterpret an accepted historical packet under a newer semantic rule;
  record the validator version used at acceptance.

## Producer checklist

Before a producer is enabled, confirm:

- [ ] It reads one allowlisted source slice with read-only credentials.
- [ ] Its packet type and reporting window are bounded.
- [ ] It emits no raw transcript, full content, credentials, private links,
      source record identifiers, or vault content.
- [ ] Unavailable values carry an allowed explicit reason.
- [ ] Retries reuse the same idempotency key.
- [ ] Validation and digest checks run before acceptance.
- [ ] Corrections create a superseding packet instead of editing history.
- [ ] Logs contain metadata and reason codes only.
