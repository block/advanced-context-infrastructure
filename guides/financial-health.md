# Financial Health — Closed Baselines and Honest Freshness

The financial-health packet and brief are designed to answer three different
questions without blending them:

1. **YTD through the prior closed month:** What is the cumulative closed-year
   position?
2. **Prior-month close:** What did the most recently closed month contribute?
3. **Month to date (MTD):** What preliminary movement is visible now?

Every financial-health output must render all three sections in that order. A
section without a usable value is still rendered with `UNAVAILABLE`, an explicit
reason, and its intended reporting window. Never omit it, replace it with zero,
or silently substitute an older period.

See the generic packet fixture in
[`templates/financial-health-packet.json`](../templates/financial-health-packet.json).

## Define the close calendar first

“Prior month” means the most recent month marked closed by the approved close
calendar—not simply the calendar month before today. Configuration must declare:

- reporting timezone;
- fiscal-year start;
- currency and unit;
- accounting basis used by the approved summary;
- close-calendar source alias;
- freshness threshold for closed and preliminary data; and
- treatment of post-close adjustments.

If the calendar says the expected month is not closed, use `NOT_CLOSED`. Do not
promote preliminary values into a closed baseline.

## Required period objects

### YTD through prior closed month

Required fields:

- label: `YTD through prior closed month`;
- fiscal-year start date;
- end date equal to the prior closed month's end date;
- availability and optional unavailable reason;
- approved metric set with unit and value when available; and
- close-calendar confirmation.

### Prior-month close

Required fields:

- label: `Prior-month close`;
- start and end dates of the same prior closed month used by YTD;
- availability and optional unavailable reason;
- the same core metric keys and units used in YTD; and
- closed status.

### Month to date

Required fields:

- label: `Month to date`;
- start of the current reporting month;
- as-of date and timestamp;
- availability and optional unavailable reason;
- preliminary status; and
- the same core metric keys and units when the source provides them.

If the approved source does not provide MTD, render for example:

```json
{
  "label": "Month to date",
  "start_date": "2030-05-01",
  "end_date": "2030-05-15",
  "availability": "UNAVAILABLE",
  "unavailable_reason": "NOT_PROVIDED",
  "note": "The approved source does not provide MTD values."
}
```

This is a valid explicit limitation, not a missing field.

## Status rules

Financial-health status is deliberately conservative:

| Condition | Brief state |
|---|---|
| All three sections available, fresh, validated, and comparable | `READY` |
| Closed YTD and prior-month close are valid; MTD is explicitly unavailable with a reason | `READY` — limitation remains visible |
| MTD is present but stale, partial, or otherwise limited | `DEGRADED` |
| YTD through prior closed month is unavailable or invalid | `BLOCKED` |
| Prior-month close is unavailable, not closed, or uses a mismatched basis | `BLOCKED` |
| Period dates disagree, arithmetic fails, currency/unit is ambiguous, or source is outside allowlist | `BLOCKED` |

A `DEGRADED` financial brief must put the limitation above the first number. A
`BLOCKED` brief still shows the three headings and reasons, but must not present a
headline decision metric as trustworthy.

## Metric shape

Each available metric should carry:

```json
{
  "value": 100000,
  "unit": "USD",
  "availability": "AVAILABLE"
}
```

Use one stable metric dictionary across periods. Generic deployments commonly
include inflow, outflow, and net, but the operator must define the approved
terms. Do not infer accounting meanings from labels alone.

Preserve numeric values as numbers, not formatted strings. Formatting belongs in
the sealed brief. If rounding is applied, declare the scale and rounding rule.

## Deterministic validation

Before acceptance, verify:

1. The prior-month close is marked closed by the approved calendar.
2. YTD ends on the exact same date as the prior-month close.
3. Prior-month dates form one complete reporting month.
4. MTD starts on the current reporting month's first date and ends on the packet
   as-of date.
5. Periods use the same currency, unit scale, and accounting basis.
6. Required metric keys exist when a section is `AVAILABLE`.
7. Net arithmetic follows the deployment's declared formula.
8. Aggregated YTD and month values pass approved reconciliation tolerances.
9. The source alias is allowlisted and data is within freshness thresholds.
10. Every unavailable section has an allowed reason and no fake substitute value.

A schema pass is not enough; these are semantic checks.

## Source minimization

The financial scout reads an approved aggregate summary, not transaction-level
records. Its credential is read-only and limited to the configured reporting
period and fields. Packets must not include account numbers, transaction IDs,
customer data, credentials, internal resource links, or raw ledger exports.

When aggregation is unavailable at the source, calculate locally or add an
approved summary view. Do not send the local vault or a detailed ledger to a
cloud scout.

## Sealed-brief presentation

A financial-health section in a sealed brief should contain:

1. status and as-of line;
2. limitations, if any;
3. YTD through prior closed month;
4. prior-month close;
5. MTD or explicit unavailable state;
6. material changes using a declared comparison basis;
7. validation notes; and
8. packet references and seal time.

Label MTD as preliminary. Never compare preliminary MTD directly with a full
closed month without a clearly named normalization method. Avoid unsupported
forecasting; a trend observation is not a forecast.

## Corrections and late close

A post-close adjustment creates a new financial packet with a new digest and a
`supersedes_packet_id`. It does not edit the prior packet or sealed brief. The
next sealed brief states that a newer close packet superseded the earlier one.

If close occurs late, the output remains `BLOCKED` with `NOT_CLOSED` for the
closed sections until an accepted packet confirms closure. Do not advance the
YTD endpoint based on the date alone.

## Review checklist

- [ ] All three period headings are present.
- [ ] YTD and prior-month close share the same closed endpoint.
- [ ] MTD is present or explicitly `UNAVAILABLE`.
- [ ] Currency, unit, basis, and date windows are visible.
- [ ] Preliminary and closed values are clearly distinguished.
- [ ] Status follows the conservative rules above.
- [ ] No transaction-level or identifying data entered the packet.
- [ ] Packet digest and immutable history are intact.
