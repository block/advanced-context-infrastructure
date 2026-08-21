# The Output Contract — Honest Briefs and Verified Writes

An output contract specifies not only what a brief contains, but whether it is
safe to use. ACI v3.0 standardizes three terminal states—`READY`, `DEGRADED`, and
`BLOCKED`—and requires explicit unavailable states for missing, stale, or
untrusted information.

This applies to session briefs, sealed Control Panel briefs, live deltas, and
write results. It complements the deterministic/probabilistic model: an agent may
synthesize and judge, but checkable status and verification rules constrain what
it may claim.

## State contract

Every operational output begins with exactly one state:

| State | Definition | Required behavior |
|---|---|---|
| `READY` | Every required input is valid, current, available, and within policy | Present the brief with as-of and seal metadata |
| `DEGRADED` | The output remains useful within one or more explicit limitations | Put limitations before recommendations and identify affected sections |
| `BLOCKED` | A required input, trust check, period, permission, validation, or verification failed | Do not present the output as a decision baseline; state the recovery action |

A state is not a confidence score. `READY` does not mean the judgment is
infallible; it means the declared contract passed. `DEGRADED` is not a polite
synonym for failure; it means the useful subset and its boundary are known.
`BLOCKED` is a stop condition.

### State precedence

The overall output must be at least as severe as its most consequential required
section:

```text
READY < DEGRADED < BLOCKED
```

An optional unavailable input may make the brief `DEGRADED`. A required
unavailable input makes it `BLOCKED`. Policy, schema, integrity, or unauthorized
scope failures are always `BLOCKED`.

## Explicit unavailable states

Every expected field or section is either:

- `AVAILABLE` with a value and as-of period; or
- `UNAVAILABLE` with one reason and, when useful, a short recovery note.

Base unavailable reasons:

| Reason | Use when |
|---|---|
| `NOT_PROVIDED` | The approved source does not expose the value |
| `NOT_CLOSED` | The required reporting period is not closed |
| `SOURCE_UNREACHABLE` | Bounded retries could not read the source |
| `PERMISSION_DENIED` | Least-privilege access did not permit the read |
| `VALIDATION_FAILED` | Received data failed schema or semantic checks |
| `STALE` | The latest valid data exceeds the freshness threshold |
| `NOT_APPLICABLE` | The field does not apply by definition |
| `REDACTED_BY_POLICY` | Policy intentionally withholds the value |

Do not use zero, an empty string, a missing heading, “N/A,” or an old unlabeled
value as a substitute. “No change observed” is valid only if every required
source was successfully checked; otherwise the delta is unavailable or limited.

## Sealed brief contract

A sealed brief is immutable and reproducible from its referenced packet set and
local vault versions. Required structure:

| # | Section | Required content |
|---|---|---|
| 1 | State banner | `READY`, `DEGRADED`, or `BLOCKED` plus one-sentence meaning |
| 2 | Scope and time | Purpose, as-of time, seal time, timezone, freshness window |
| 3 | Limitations | Every unavailable or stale required/optional input, before conclusions |
| 4 | What matters | Synthesized priority items, status-reasoned and ordered by consequence |
| 5 | Domain sections | Expected sections rendered even when unavailable |
| 6 | Actions | Candidate actions, owner/decision needed, and deadlines; never autonomous execution |
| 7 | Audit | Packet references, routed vault versions, validation and reconciliation results |
| 8 | Next decision | A focused human decision or bounded next step |

The brief records its packet IDs and file versions; it does not embed raw packet
payloads, raw transcripts, or a copy of the vault.

### Quality bar

1. **Synthesize, do not dump.** Source records become status and meaning.
2. **Lead with time and consequence.** Do not force the reader to sort.
3. **Status-reason every flag.** State where it stands, why, and what depends on
   it.
4. **Separate fact, inference, and recommendation.** Label each when ambiguity
   could matter.
5. **Do not guess across unavailable inputs.** Narrow the claim or block it.
6. **Preserve expected headings.** A missing section is visible as unavailable.
7. **Close with a focused decision.** Never end with an unbounded “what now?”

## Financial-health addendum

Every financial-health brief renders, in this order:

1. **YTD through prior closed month**;
2. **prior-month close**; and
3. **MTD**, or an explicit `UNAVAILABLE` reason.

YTD and prior-month close must share the same closed endpoint. MTD is labeled
preliminary. If either closed baseline is unavailable or invalid, the financial
section is `BLOCKED`. Explicitly unavailable MTD with a stated reason may remain `READY` when both closed baselines are current and valid; the limitation must remain visible. Stale or partial MTD makes the section `DEGRADED`.

See [Financial Health](financial-health.md) for period and validation rules.

## Bounded live-delta contract

A live delta is never part of the sealed brief. It is a separate, visibly
labeled view with:

- brief seal time and delta query time;
- allowlisted source aliases checked;
- bounded lookback, call count, record count, and timeout;
- changes observed since seal, with facts separated from interpretation;
- explicit unavailable sources; and
- its own `READY`, `DEGRADED`, or `BLOCKED` state.

A live delta cannot edit the sealed brief, accepted packets, canonical vault, or
external systems. If there are no observed changes but a required delta source
was unreachable, state `DEGRADED — no changes observed in the sources that were
available`; do not state “nothing changed.”

## Write-verification contract

An agent may never report a canonical or external write as `READY` until it
completes this loop:

1. **Propose** the exact change and target scope.
2. **Approve** through an explicit human decision tied to that diff.
3. **Execute** with the least-privilege writer.
4. **Read back** the target.
5. **Verify** new content is present, removed content is gone, and unrelated
   content remains intact.
6. **Report** the state and evidence.

A tool success response is not proof that reality changed.

| Write result | State |
|---|---|
| Exact change read back and verified | `READY` |
| Write submitted, target readable later, and no unsafe reliance is allowed before verification | `DEGRADED — submitted but unverified` |
| Required read-back failed, target differs, scope expanded, or partial multi-file write occurred | `BLOCKED` |

For vault writes, scheduled agents cannot reach this loop at all. A local
canonical writer acts only after human approval. External writes use a separate
human-initiated workflow; they are never a side effect of scheduled collection.

## Examples

### Ready

```text
READY — all required inputs passed freshness, policy, and validation checks.
As of: 2030-05-15 07:00 UTC | Sealed: 2030-05-15 07:03 UTC
```

### Degraded

```text
DEGRADED — the closed financial baseline is valid; MTD is unavailable because
its approved source does not provide preliminary values. Do not infer current-
month movement from the closed baseline.
```

### Blocked

```text
BLOCKED — prior-month close is not confirmed by the approved close calendar.
Do not use the financial section as a decision baseline. Re-run after close is
confirmed or repair the calendar permission.
```

## Adoption checklist

- [ ] Every operational output begins with one terminal state.
- [ ] Required and optional inputs are classified in configuration.
- [ ] Every expected section is present or explicitly unavailable.
- [ ] Limitations appear before conclusions and recommendations.
- [ ] Sealed content is immutable and references its basis packets.
- [ ] Live delta is bounded and visually separate.
- [ ] Financial health always shows the three required period sections.
- [ ] Writes require exact-diff approval and read-back before `READY`.
- [ ] No scheduled workflow performs a vault or external write.
