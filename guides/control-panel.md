# ACI Control Panel

The **ACI Control Panel** is an optional orchestration layer for a local ACI
vault. It schedules narrow collection jobs, validates their outputs, and gives a
human one place to see whether a brief is safe to use. It is not a second vault,
a transcript store, or an autonomous operator.

Start with the template in
[`templates/control-panel-config.yaml`](../templates/control-panel-config.yaml).
For a plain-language setup path, use the
[non-engineer checklist](control-panel-checklist.md).

## The v3.0 architecture

```text
scheduled triggers
        ↓
orchestrator (policy, idempotency, retries)
        ↓
cloud or local agent runtime
        ↓
narrow, read-only source skills
        ↓
immutable, schema-validated packets
        ↓
local canonical-vault synthesizer
        ↓
sealed brief
        ↓
optional bounded live delta
```

The arrows describe data flow, not permission inheritance. Each component gets
only the permissions required for its step.

| Component | May read | May write | Must not do |
|---|---|---|---|
| Scheduled trigger | Schedule metadata | A trigger event | Read sources or the vault |
| Orchestrator | Config, run metadata | Run records, dispatch requests | Read the full vault or source content |
| Scout runtime | One job's allowlisted source slice | One packet to the packet sink | Write to a source, vault, or external destination |
| Packet validator | Incoming packet and schema | Validation result or quarantine record | Repair content silently |
| Local synthesizer | Valid packets and routed local vault files | Sealed brief and proposed-change staging area | Mutate the canonical vault or publish externally |
| Canonical writer | Human-approved change and designated vault files | Approved local vault files | Expand scope or publish externally without separate approval |
| Live-delta reader | Explicitly allowlisted source slice | Labeled delta section in a new brief view | Rewrite the sealed brief or canonical vault |

A **scout** is always read-only with respect to its source. A **canonical
writer** is local, narrowly scoped by file, and gated by human approval. The two
roles must use separate credentials and should not run in the same process.
See [Multi-Agent Vault](multi-agent-vault.md) for the full role model.

## Control plane and data plane

Keep two concerns separate:

- **Control plane:** schedules, source aliases, permission policy, schemas,
  retry limits, status rules, and rollout flags. It contains no source records.
- **Data plane:** minimal normalized facts moving through immutable packets into
  a local sealed brief.

The control panel reads metadata from both planes, but it must not become a
content warehouse. A useful screen shows run status, freshness, packet count,
validation failures, and operator actions. It does not show raw messages or a
copy of the vault.

## Required invariants

These are release-level requirements, not optional recommendations. The canonical quality contract for each deployment must include the invariant that **deterministic mechanisms cannot self-modify**; see [Deterministic vs. Probabilistic](deterministic-vs-probabilistic.md). Agents operating a mechanism are read/execute-only; changes use a separate approved maintenance workflow.

1. **The canonical vault stays local.** Cloud runtimes never receive a copy of
   the entire vault. If a job needs context, provide a minimal, purpose-built
   prompt or policy fragment with no canonical content.
2. **Sources are allowlisted.** Every job names a source alias, a narrow skill,
   a read window, and permitted fields. Deny access by default.
3. **Collection is read-only.** Scheduled agents cannot modify source systems,
   send messages, acknowledge items, update records, or write to the vault.
4. **Packets contain curated facts, not capture exhaust.** Do not include raw
   transcripts, full message bodies, attachment bytes, hidden prompts,
   credentials, or a vault snapshot.
5. **Packets are immutable.** Accept a packet once, validate it, hash it, and
   never edit it in place. Corrections arrive as a new packet that identifies
   the superseded packet.
6. **Canonical writes are human-gated.** The local synthesizer may stage a
   proposed change. A human approves the exact diff before a designated writer
   applies and reads it back.
7. **Outputs state their health.** Every packet and brief is `READY`,
   `DEGRADED`, or `BLOCKED`; missing values use an explicit unavailable reason.
8. **A sealed brief stays sealed.** A bounded live delta is visibly separate,
   has its own timestamp, and never alters the sealed source set.

## The run lifecycle

### 1. Trigger

A scheduler emits the schedule name and intended run time. It carries no source
content. Manual re-runs use the original intended run time so they produce the
same idempotency key.

### 2. Orchestrate

The orchestrator:

- checks that the schedule and source skill are enabled;
- computes an idempotency key from the schedule, intended run time, packet type,
  and configuration version;
- rejects or returns the existing result for duplicate requests;
- dispatches the job with a short-lived, least-privilege credential;
- applies bounded retries only to transient failures; and
- records content-free run metadata.

### 3. Collect through narrow skills

A source skill is a small adapter such as “read approved calendar summaries for
one day” or “read the approved financial summary for one reporting period.” It
must reject resources and fields outside its allowlist. Filtering should happen
at the source whenever possible.

### 4. Produce and validate an immutable packet

The scout normalizes the minimum facts needed by the synthesizer and emits a
packet conforming to
[`templates/packet.schema.json`](../templates/packet.schema.json). The receiver
validates schema, policy, reporting window, and digest before moving the packet
to an append-only accepted area. Invalid packets go to quarantine with a reason;
they never enter synthesis.

### 5. Synthesize locally

The local synthesizer reads only accepted packets and vault files routed by the
operational index. It resolves no missing fact by guessing. It creates:

- a **sealed brief** with packet references, an as-of timestamp, status, and
  explicit unavailable states; and
- when appropriate, a **proposed vault patch** in a staging directory.

A proposed patch is not a canonical write. Approval and read-back verification
remain separate steps.

### 6. Add a bounded live delta when requested

A live delta is optional and off by default. When a human asks for it, the
reader may use only configured skills, look back only within the configured
window, make no more than the configured number of calls, and stop at the time
limit. The delta reports what changed since the seal time and labels unavailable
sources. It cannot replace or silently amend the sealed brief.

## Status model

| State | Meaning | Operator action |
|---|---|---|
| `READY` | All required packets are valid and current; no required field is unavailable | Use the brief, still applying normal judgment |
| `DEGRADED` | The brief is usable within a stated limitation | Read the limitation before acting; refresh or repair when practical |
| `BLOCKED` | A required packet, period, validation, or trust check failed | Do not use the brief as a decision baseline |

The state is monotonic toward caution: the brief's state must be at least as
severe as its most consequential required input. See
[The Output Contract](output-contract.md) for rendering rules.

## Security and privacy baseline

- Use separate service identities per source skill and environment.
- Grant read-only access to named resources, fields, and time windows.
- Prefer short-lived credentials; never place secrets in YAML, packets, briefs,
  logs, or the vault.
- Encrypt packet transport and packet storage; keep decryption local when the
  runtime permits it.
- Keep cloud logs content-free. Log run keys, timestamps, state transitions,
  counts, durations, and error categories only.
- Retain packets for a defined period, then delete them according to policy.
  Never use a packet directory as indefinite raw storage.
- Reject raw transcripts and unbounded text before packet acceptance.
- Do not grant any scheduled component an external write scope.

## Reliability and observability

### Idempotency and retries

A retry must not create duplicate accepted packets or duplicate briefs. Store
one terminal result per idempotency key. Retry only transient categories such as
rate limits and temporary network failures. Do not retry permission denial,
policy rejection, schema failure, or an invalid reporting period until a human
changes the cause. Use exponential backoff with jitter and a low maximum
attempt count.

### Minimum telemetry

Record these metadata fields without source content:

- intended run time, actual start, and finish;
- configuration version and packet schema version;
- source alias and skill name;
- attempt count and terminal state;
- records observed, fields emitted, and bytes emitted;
- validation result and unavailable reason codes;
- packet digest and sealed-brief identifier;
- age of the newest required packet; and
- approval and read-back result for any canonical write.

Alert on missed schedules, repeated retries, quarantined packets, stale required
inputs, `BLOCKED` briefs, unexpected volume changes, and attempted permission
expansion.

## Rollout and rollback

Use progressive exposure:

1. **Schema-only:** validate hand-built packets; do not schedule anything.
2. **Shadow:** scouts run, but packets do not feed a brief.
3. **Compare:** generate sealed briefs alongside the existing manual workflow.
4. **Canary:** enable one low-risk schedule and require manual review.
5. **Expand:** add one allowlisted source at a time.

Define rollback before canary:

- disable schedules with one control-plane flag;
- revoke the scout credential;
- stop packet promotion while preserving immutable evidence;
- restore the previous versioned config and schema;
- regenerate a brief only from packets accepted under the restored policy; and
- leave the canonical vault unchanged unless an approved rollback diff is
  applied and verified.

Rollback never edits historical packets or sealed briefs. It changes which
future runs are accepted.

## Related guides

- [Control Panel Setup Checklist](control-panel-checklist.md)
- [Packet Contract](packet-contract.md)
- [Scheduled Agents](scheduled-agents.md)
- [Financial Health](financial-health.md)
- [Output Contract](output-contract.md)
- [Multi-Agent Vault](multi-agent-vault.md)
