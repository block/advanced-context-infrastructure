# Scheduled Agents — Safe Collection Without Autonomous Action

Scheduled agents make ACI proactive, but they also introduce a new trust
boundary. In v3.0, every scheduled agent is a **read-only scout**: it collects a
small allowlisted slice, emits an immutable packet, and stops. It cannot write to
the canonical vault or any external source.

Use this guide with [ACI Control Panel](control-panel.md) and the
[`control-panel-config.yaml`](../templates/control-panel-config.yaml) template.

## Role boundaries

| Role | Location | Capability |
|---|---|---|
| Trigger | Scheduler | Emits time and schedule metadata only |
| Orchestrator | Control plane | Authorizes, deduplicates, dispatches, retries, and records state |
| Scout | Cloud or local runtime | Reads one allowlisted source through one narrow skill; emits one packet |
| Validator | Packet boundary | Validates, hashes, accepts, or quarantines |
| Synthesizer | Local runtime | Reads accepted packets and routed vault files; creates a sealed brief and optional proposed patch |
| Canonical writer | Local, human-gated | Applies an approved diff to designated vault files and reads it back |

Do not combine scout and canonical-writer credentials. A process that can both
read a broad source and write canon defeats the safety model.

## Designing a schedule

Every schedule declares:

- a stable schedule name;
- a timezone and daylight-saving policy;
- the intended trigger expression;
- one packet type;
- one scout job and runtime class;
- required source skills;
- maximum execution time;
- freshness deadline;
- retry policy;
- packet size and record-count limits; and
- whether the schedule is disabled, shadow, canary, or active.

A schedule is not permission. The job still needs a source allowlist and a
read-only credential.

### Choose cloud or local deliberately

Use a cloud runtime when the approved source is already remote, the packet can be
minimal, and no vault context is required. Use a local runtime when collection
needs local-only material or policy prohibits remote processing. In both cases,
the scout remains narrow and read-only. The canonical vault is never uploaded to
make a cloud job easier.

## Narrow source skills

A source skill is safer than a general-purpose connector because its interface
expresses the job's maximum scope. A good skill accepts only bounded parameters,
for example:

```text
read_summary(source_alias, window_start, window_end, fields)
```

The implementation checks all four parameters against configuration. It should
not expose arbitrary query text, arbitrary URLs, “read all,” or write methods.
Prefer aggregate or summary endpoints. Apply field filtering at the source and a
second redaction pass before packet creation.

Each skill has a deny-by-default allowlist:

- approved source aliases;
- approved resource aliases within each source;
- approved fields;
- maximum lookback and lookahead;
- maximum records and bytes; and
- allowed packet types.

## Orchestration and idempotency

Compute an idempotency key from stable control-plane facts:

```text
schedule name + intended run time + packet type + config version
```

Store one terminal result per key. The intended run time does not change during
a retry or manual replay. Required behavior:

| Situation | Behavior |
|---|---|
| Same key, same request, run active | Return current run state; do not dispatch again |
| Same key, same request, run complete | Return existing result and packet reference |
| Same key, different request | Reject as a conflict and alert |
| New key | Create one run and dispatch once |

Packet acceptance and sealed-brief creation use the same principle. Idempotency
must cover the whole route, not only job dispatch.

## Retries and failure classes

Use exponential backoff with jitter and a low attempt cap. Retry only transient
errors:

| Category | Retry? | Result after final attempt |
|---|---|---|
| Temporary network failure | Yes | Explicit `SOURCE_UNREACHABLE` |
| Rate limit with safe retry time | Yes | Explicit `SOURCE_UNREACHABLE` |
| Runtime interruption before packet acceptance | Yes, same key | Resume or return existing result |
| Permission denied | No | `PERMISSION_DENIED`; alert operator |
| Source outside allowlist | No | Policy rejection; `BLOCKED` |
| Schema or semantic validation failure | No | Quarantine; `VALIDATION_FAILED` |
| Reporting period not closed | No | `NOT_CLOSED`; follow period policy |
| Attempted write or permission expansion | No | Stop, revoke, and investigate |

Do not let retries broaden a query, increase the time window, switch sources, or
drop validation requirements.

## Observability without surveillance

Record enough metadata to operate the system, not enough content to recreate the
source. A run log may contain:

- schedule, job, skill, source alias, and config version;
- intended, start, and finish timestamps;
- attempt number, duration, and state transition;
- aggregate records observed and packet bytes;
- packet digest and validation reason codes; and
- freshness age and seal result.

It must not contain raw messages, full source responses, vault excerpts,
credentials, private resource links, provider record identifiers, prompts that
embed canonical content, or packet payload copies.

Useful service indicators include schedule success rate, duplicate suppression,
retry rate, packet quarantine rate, freshness lag, synthesis latency, and count
of briefs by `READY` / `DEGRADED` / `BLOCKED`.

## Human approval and external effects

A scheduled path ends at a packet or sealed brief. It never:

- sends or edits a message;
- updates a ticket, calendar item, financial system, or document;
- approves a transaction;
- changes access controls;
- writes directly to canonical vault files; or
- publishes a brief.

The local synthesizer may create a proposed patch in staging. A human reviews
the exact diff, approves its file scope, and invokes the canonical writer. The
writer reads the target back before reporting success. External writes require a
separate, explicit human action and are outside the scheduled collection path.

## Missed and late schedules

A late job keeps its original `scheduled_for` timestamp and declares its actual
`produced_at`. The brief evaluates freshness from both. Do not relabel a late
packet as current.

If a schedule is missed:

1. mark the expected packet unavailable;
2. derive `DEGRADED` or `BLOCKED` from the output contract;
3. alert with content-free metadata;
4. allow a manual replay with the original intended time; and
5. do not silently substitute a packet from another period.

## Bounded live delta

A live delta is a separate, on-demand read after a brief is sealed. Configure all
bounds in advance:

- disabled by default;
- human-initiated only;
- allowlisted skills only;
- lookback beginning no earlier than the seal time, subject to a small maximum;
- maximum calls and records;
- short wall-clock timeout; and
- no writes or vault mutation.

Render the delta under its own heading with query time, source aliases, and
status. “No change observed” is valid only when every required delta source was
reachable; otherwise list unavailable sources.

## Safe rollout

1. Validate configuration and packet fixtures locally.
2. Run the job manually with synthetic or non-sensitive test data.
3. Enable **shadow** mode: collect and validate, but do not synthesize.
4. Compare packet summaries with the approved manual source.
5. Enable one **canary** schedule with operator review.
6. Measure freshness, duplicate suppression, retries, and quarantines.
7. Expand one source and one schedule at a time.

## Rollback checklist

- [ ] Disable the affected schedule.
- [ ] Revoke or suspend its credential if policy may have been breached.
- [ ] Stop promotion from incoming to accepted packets.
- [ ] Preserve accepted packets and sealed briefs as immutable evidence.
- [ ] Restore the previous versioned config, schema, and skill package.
- [ ] Re-run validation before re-enabling shadow mode.
- [ ] Confirm no canonical vault or external write occurred autonomously.
