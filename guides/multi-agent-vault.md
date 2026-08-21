# Multi-Agent Vault — One Canon, Different Permissions

The vault can coordinate multiple agents without becoming a shared free-for-all.
ACI v3.0 makes the central distinction explicit:

- a **read-only scout** observes one allowlisted source slice and emits an
  immutable packet; and
- a **canonical writer** applies a human-approved local diff to designated vault
  files and verifies the result.

Most agents should be scouts or local read-only synthesizers. Canonical writers
are exceptional, local, narrow, and human-gated. No scheduled agent writes to
the vault or an external system.

```text
scheduled trigger → orchestrator → read-only scout → immutable packet
                                                    ↓
local vault (read only) → local synthesizer → sealed brief + proposed diff
                                                    ↓
                                         human approval gate
                                                    ↓
                                      local canonical writer
                                                    ↓
                                         read-back verification
```

This separation keeps collection portable while preserving one trusted local
canon. Different models and runtimes can participate because the contract lives
in files and packets, not in one vendor's memory service.

## Agent roles

| Role | Reads | Writes | Typical lifetime |
|---|---|---|---|
| Read-only scout | One allowlisted source through one narrow skill | One immutable packet to the packet sink | Scheduled or on demand |
| Packet validator | Incoming packet, schema, and allowlist policy | Acceptance or quarantine metadata | Event-driven |
| Local synthesizer | Accepted packets and routed vault files | Sealed brief and proposed diff in staging | Scheduled or on demand |
| Canonical writer | Human-approved diff and owned vault files | Approved local vault files | On demand only |
| Live-delta reader | Small allowlisted source window | Labeled delta view | Human-initiated and bounded |
| External actor | Approved instruction and one target | One external change, followed by read-back | Human-initiated only; outside scheduled collection |

An agent may hold only one of these capability profiles during a run. In
particular, do not combine scout and canonical-writer credentials.

## Read-only scouts

A scout does not read the full vault. It receives only:

- a purpose-built job instruction;
- source and field aliases from a deny-by-default allowlist;
- a bounded time window and result limit;
- a short-lived read credential; and
- the packet contract for its one output type.

It cannot call arbitrary source APIs, broaden a query, write back to the source,
or update local canon. Its output excludes raw transcripts, complete messages,
attachment bytes, credentials, private links, provider record identifiers,
prompt traces, and vault content.

A cloud scout is acceptable only when its task needs no vault context and its
minimal packet is approved for remote processing. Never upload the entire vault
to make a cloud scout convenient.

## Local synthesizers

A synthesizer is read-only with respect to canon. The operational index routes it
to only the vault files needed for the brief. It combines those files with
accepted, schema-validated packets and produces:

1. an immutable sealed brief with packet references and status; and
2. if canon may need an update, an exact proposed diff in a staging directory.

The synthesizer does not apply its own proposal. Separating proposal from
execution makes review meaningful and preserves the deterministic write gate.

## Canonical writers

A canonical writer is a local capability, not a general agent personality. It
receives one approved diff, an explicit file scope, and no source credentials.
It must:

1. confirm the approval refers to the exact diff and current file versions;
2. reject files outside its ownership partition;
3. apply the change locally;
4. read the changed files back;
5. verify required new content is present and replaced content is gone;
6. report `READY`, `DEGRADED`, or `BLOCKED` for the write result; and
7. leave external publication to a separate explicit action.

If read-back cannot run, the result is not `READY`. The writer reports the
change as unverified and the workflow is `DEGRADED` or `BLOCKED` according to
whether the unverified write can be safely ignored or must be reversed.

## Coordination rules

### Rule 1 — Default every agent to read-only

Start with no write capability. Add a canonical writer only when a demonstrated
workflow requires it, and keep human approval between synthesis and execution.
An agent that cannot reliably follow the quality contract remains read-only.

### Rule 2 — Partition canonical write ownership by file

Two canonical writers must never own the same file. Partition ownership by file
or directory and record it in the operational index. Reads are routed by need;
writes are restricted by ownership.

### Rule 3 — One canonical owner for the master action list

Actions are a high-collision surface. Designate exactly one canonical writer for
the action tracker. Scouts and specialist agents surface candidate actions in
packets or proposed diffs; they never write the tracker directly.

### Rule 4 — Scope specialists narrowly

A specialist gets its routed project files or source skill, not the whole vault.
A narrow context protects unrelated canon and preserves attention for the task.

### Rule 5 — Use one contract for all proposals and writes

Every proposed change names the target files, exact diff, basis packets, as-of
time, and expected verification. Every canonical write follows the same
approval and read-back rules, regardless of model or runtime.

### Rule 6 — Keep external writes out of the scheduled path

A scheduled trigger may lead to a packet and sealed brief, never to a sent
message, changed source record, published document, or canonical vault update.
An external action needs its own human approval, least-privilege tool, and
read-back verification.

## Collision and stale-base handling

A proposal records the digest or version of every target file it read. If a
target changed before approval, the writer rejects the stale proposal. The
synthesizer must rebuild it against current canon; the writer never attempts an
LLM-generated merge while holding write permission.

Use atomic local writes where possible: write a temporary file, validate it,
then replace the target. A partial multi-file write is `BLOCKED`; roll back to
the pre-approved versions and report which files were verified.

## Handoffs

A safe handoff contains curated state, not session history:

- purpose and bounded scope;
- packet or sealed-brief references;
- explicit assumptions and unavailable inputs;
- candidate actions or proposed diff;
- required human decision; and
- expiry or freshness time.

Do not hand off raw transcripts. The receiving agent reads current canon and the
bounded handoff rather than inheriting another agent's full context window.

## Local versioning

Use local version control or another local snapshot mechanism beneath prose
version notes. Do not configure a remote for a vault containing sensitive
context. Before a canonical write, capture the current local version; after the
write, record the verified diff. This supplies deterministic recovery without
turning a cloud repository into a context store.

## Minimum safe adoption

1. Inventory agents and classify each one by the role table above.
2. Remove write scopes from all scheduled and source-reading agents.
3. Create source allowlists and narrow skills for scouts.
4. Route accepted packets to a local read-only synthesizer.
5. Put proposed changes in staging, never in the canonical vault.
6. Assign non-overlapping files to the few canonical writers that remain.
7. Require exact-diff approval and read-back verification.
8. Test stale-base rejection, partial-write rollback, and the schedule kill
   switch before enabling automation.

For packet details, see [Packet Contract](packet-contract.md). For scheduling and
retries, see [Scheduled Agents](scheduled-agents.md). For status rendering, see
[The Output Contract](output-contract.md).
