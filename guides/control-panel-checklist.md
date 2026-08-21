# ACI Control Panel — Non-Engineer Setup Checklist

This checklist helps an operator set up the **ACI Control Panel** without needing
to design the architecture. It assumes a technical helper has installed the
runtime and source connectors. You decide what may be read, when it may run, and
whether the results are safe to use.

The safest default is **off**. Complete one stage at a time and do not enable a
schedule until every checkbox in that stage is true.

## Before you begin

You will need:

- a local ACI vault that already works manually;
- a copy of
  [`templates/control-panel-config.yaml`](../templates/control-panel-config.yaml);
- a local folder for incoming, accepted, and quarantined packets;
- a local folder for sealed briefs and proposed changes;
- the name of a technical helper who can configure read-only access; and
- one low-risk, approved summary source for the first test.

You do **not** need to provide the helper with your whole vault. Do not paste
passwords, access tokens, raw messages, private links, or vault contents into the
configuration file.

## Stage 1 — Choose the boundaries

- [ ] I wrote the reporting timezone in the config.
- [ ] I selected only one low-risk schedule for the first test.
- [ ] I selected one source alias and described exactly what summary it may read.
- [ ] I listed the allowed fields and time window.
- [ ] I confirmed the source account is read-only.
- [ ] I confirmed the scout cannot send, edit, acknowledge, approve, or delete
      anything in the source.
- [ ] I confirmed cloud jobs cannot access or receive a copy of the entire vault.
- [ ] I confirmed raw transcripts, full message bodies, attachments, credentials,
      source record identifiers, and private links are forbidden from packets.
- [ ] I left all schedules disabled.

**Stop if any boundary is unclear.** A vague allowlist is not an allowlist.

## Stage 2 — Confirm local folders and roles

Ask the technical helper to show you each folder rather than only saying it
exists.

- [ ] `incoming` receives new packets but is not trusted yet.
- [ ] `accepted` is append-only and contains only validated packets.
- [ ] `quarantine` holds rejected packets and a reason.
- [ ] `sealed-briefs` holds immutable run outputs.
- [ ] `proposed-changes` is separate from the canonical vault.
- [ ] The local synthesizer can read only the routed vault files it needs.
- [ ] The local synthesizer cannot edit the canonical vault.
- [ ] A separate canonical writer can act only after I approve an exact diff.
- [ ] The writer reads changed files back before reporting success.
- [ ] No scheduled role has external write permission.

## Stage 3 — Review the configuration

Open the YAML file as plain text. Check:

- [ ] `display_name` says `ACI Control Panel`.
- [ ] `enabled` is `false` for every schedule.
- [ ] The source aliases are generic labels, not private URLs or provider IDs.
- [ ] Every source says `read_only: true`.
- [ ] Each schedule names one bounded job and packet type.
- [ ] Retry attempts and timeouts are small and finite.
- [ ] The packet schema path points to `templates/packet.schema.json`.
- [ ] The synthesizer is `local_only` and vault access is `read_only`.
- [ ] Live delta is disabled by default and has call, record, lookback, and time
      limits.
- [ ] Logs exclude content and record metadata only.
- [ ] Rollback has a one-step schedule disable flag.

Run the project's YAML validation before continuing. If the file fails to parse,
do not “fix” it by deleting unfamiliar safety fields; ask the technical helper.

## Stage 4 — Test with a synthetic packet

A synthetic packet contains invented, non-sensitive values.

- [ ] The test packet passes JSON parsing and schema validation.
- [ ] Its digest is recomputed and matches.
- [ ] A duplicate submission returns the existing result instead of creating a
      second accepted packet.
- [ ] A changed packet with the same idempotency key is quarantined.
- [ ] A packet containing a forbidden raw-content field is rejected.
- [ ] A packet with an unapproved source alias is rejected.
- [ ] An unavailable field appears with a specific reason—not zero or blank.
- [ ] No canonical vault file changes during the test.

## Stage 5 — Run in shadow mode

Shadow mode reads and validates, but its packets do not feed a brief.

- [ ] I changed only the selected test schedule to `shadow`.
- [ ] One scheduled run occurred at the intended local time.
- [ ] The run log contains timestamps, counts, state, and reason codes only.
- [ ] The packet contains normalized facts, not raw source content.
- [ ] The source alias and reporting window match the allowlist.
- [ ] The packet arrived once, validated, and moved to accepted storage.
- [ ] A failed test produced `DEGRADED` or `BLOCKED`; it did not pretend to be
      complete.
- [ ] I compared the packet summary with the approved source.

Repeat shadow runs until duplicate suppression, freshness, and unavailable
states behave as expected.

## Stage 6 — Create and inspect a sealed brief

- [ ] The brief begins with `READY`, `DEGRADED`, or `BLOCKED`.
- [ ] It shows seal time, as-of time, and packet references.
- [ ] Missing or stale information is explicitly unavailable with a reason.
- [ ] It summarizes facts instead of dumping source records.
- [ ] It distinguishes sealed content from any live delta.
- [ ] A live delta cannot change the sealed brief or vault.
- [ ] A proposed vault change is in staging and shows an exact diff.
- [ ] Nothing is published or written externally.

For financial health, also confirm:

- [ ] YTD through the prior closed month is shown.
- [ ] Prior-month close is shown.
- [ ] MTD is shown or explicitly unavailable.
- [ ] Closed and preliminary values are clearly labeled.

## Stage 7 — Canary and approval

Canary means one low-risk schedule is active with close review.

- [ ] Rollback steps were tested before enabling canary.
- [ ] I enabled only one schedule.
- [ ] I know where missed-run, retry, quarantine, and blocked alerts appear.
- [ ] I review every sealed brief during canary.
- [ ] I approve proposed vault changes one diff at a time.
- [ ] I verify the target file after each approved write.
- [ ] I keep external actions outside this workflow.

Do not add a second source until the first has a stable operating history and no
unexplained scope expansion.

## How to read the status

| Status | Plain meaning | What to do |
|---|---|---|
| `READY` | Required inputs passed the configured checks | Use as a prepared brief, not as automatic authority |
| `DEGRADED` | Useful, but a named limitation exists | Read the limitation first; avoid decisions that depend on it |
| `BLOCKED` | A required trust or data condition failed | Do not use as the decision baseline; repair the cause |

`UNAVAILABLE` is not the same as zero or “nothing happened.” Read the reason:
source unreachable, permission denied, not closed, stale, not provided, not
applicable, validation failed, or redacted by policy.

## Emergency stop and rollback

If content appears that should not have been collected, a job tries to write, or
scope is unclear:

1. Disable all schedules.
2. Ask the technical helper to revoke the affected scout credential.
3. Stop packet promotion; do not delete or edit accepted evidence.
4. Confirm that the canonical vault and external sources did not change.
5. Restore the previous versioned config, schema, and skill.
6. Record the policy failure using content-free metadata.
7. Restart in shadow mode only after review.

Rollback never edits historical packets or sealed briefs. It prevents future
runs from using the faulty configuration.

## Monthly operator review

- [ ] Remove sources and fields no longer needed.
- [ ] Reconfirm every credential is read-only and least-privilege.
- [ ] Review missed runs, retries, quarantines, and blocked briefs.
- [ ] Confirm retention deletes expired packets according to policy.
- [ ] Test one unavailable state and one duplicate run.
- [ ] Test the disable-and-rollback path.
- [ ] Review whether any staged change bypassed human approval.
- [ ] Keep the control panel generic; do not add personal practices or private
      implementation details to shared templates.
