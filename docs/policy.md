# Calendar policy and API

A plant calendar answers two separate questions. Which parts of a time window were staffed?
At what instant could the receiving operation accept an arrival? The original JSON fields
are defined in [SPEC.md](../SPEC.md). The examples below add resource scopes, history and
precise operations without changing those fields.

## Describe one plant

Use the plant's IANA name, a version label, and a complete weekly template. Spelling and
case must match the installed IANA catalog. A plant name distinguishes two sites in the
same zone. When omitted, the zone serves as its name. Each resource has its own schedule
or an empty object to inherit the plant schedule.

```json
{
  "plant": "Lake",
  "zone": "America/New_York",
  "version": "weekday",
  "weekly": {
    "mon": [["08:00", "16:00"]],
    "tue": [["08:00", "12:00"], ["13:00", "16:00"]]
  },
  "cutoff": "15:00",
  "closed_dates": ["2026-01-19"],
  "resources": {
    "dock": {"weekly": {"tue": [["08:15", "16:00"]]}},
    "line": {}
  },
  "outages": [{
    "kind": "maintenance",
    "resource": "line",
    "reason": "Guard check",
    "start": "2026-01-20T08:30-05:00",
    "end": "2026-01-20T08:45-05:00"
  }]
}
```

For Tuesday 08:00–09:00, the plant supplies 60 minutes and the line supplies 45.
Requiring both the line and the dock leaves 30. A receipt requiring only the dock can
start at 08:15. A line outage alone cannot postpone that receipt.

### Which minutes count

- All intervals are **[start, end)** on the UTC timeline. Equal endpoints form an empty
  query. Reversed instants are an error. Adjacent staffed pieces can hold continuous
  work even across a receiving cutoff or a change of shift.
- Use `mon tue wed thu fri sat sun` keys and 24-hour `HH:MM` pairs. Omitted weekdays
  have no shift. Equal clocks and overlaps, including Sunday carry-in to Monday,
  are invalid. For full-day coverage use two touching shifts, such as 00:00–12:00
  and 12:00–00:00. Weekly templates must be nonoverlapping before exceptions.
- The local shift start owns the entire shift. A `closed_dates` entry cancels shifts
  starting that day. A Saturday holiday leaves Friday night intact. Resource templates
  use their own starting dates. Output time is always grouped by the plant shift start.
- Select resources explicitly. All selected resources must be available simultaneously
  with the plant. An inherited template follows the plant across revisions. A separate
  resource template can narrow availability. Extra capacity outside the plant shift
  requires an explicit plant schedule change.
- `outages` subtract actual elapsed intervals. An omitted or null `resource` covers
  the plant. A named one applies when that resource is selected. Use `maintenance` or
  `emergency`, a nonblank reason and positive-duration offset-bearing local endpoints.
  Both kinds remove time, including overnight carry-in. Overlapping exclusions appear
  together in the evidence and remove time once. An outage without `recorded_at` is
  treated as part of the initial policy.
- The optional `cutoff` belongs to the shift start date. At or after that clock the
  shift cannot receive, even in its overnight tail. Use null for no cutoff. The cutoff
  never subtracts staffed time.
- Searches include carry-in, shifts starting on the arrival date, and shifts starting on
  the next `search_days` dates. The default is 14. An integer from 0 to 3,660 is allowed.
  An overnight shift on the final permitted start date can extend beyond midnight.
  Receipt may be later than the end of the measurement window.

## Instants, observations and versions

A string used as a plant reading is a local `YYYY-MM-DDTHH:MM` or
`YYYY-MM-DDTHH:MM:SS` with an optional numeric offset or `Z`. Hours must be 00–23.
Use 00:00 on the next date for midnight. Numeric offsets use `±HH:MM`, with
`±HH:MM:SS` available for historical rules. Any supplied offset
must actually occur there. In New York, 08:00Z is **not** a spelling of 08:00
local in January. A UTC datetime object is an absolute instant and can be passed directly
to another plant. `instant_utc("2026-01-20T13:00Z", "arrival")` constructs one.
Datetimes must use `datetime.UTC` and whole seconds. No API consults the host clock
or the host's local zone.

For each local reading the resolver tries both folds, converts each candidate through UTC,
and keeps distinct instants that restore the same reading. A missing reading yields
`nonexistent_time`. An impossible supplied offset yields `invalid_offset`. A repeated
reading without an offset yields `ambiguous_time`. For New York, 2026-11-01 01:30 can
mean either 05:30Z or 06:30Z. Confirm the observation before choosing. The input itself
must be corrected for a spring gap. An ambiguous or missing **policy** boundary in a
needed shift is a policy error. Template boundaries support no implicit fold choice.
A shift with a bad boundary can be skipped only if it is outside the relevant scope.
For example, a one-second wait before 00:10 needs no 02:30 shift. Where a label has
two possible offsets, both projections must be out of range to disregard it. The
projections never become a substitute instant for a gap. The same restriction
applies when an overnight shift ends at a repeated midnight.

### Corrections and as-known selection

- Put `as_of` on the request, or pass it to `PlantCalendar.open`. It is required if
  there are revisions or recorded outages. It limits **knowledge**, not the start and
  end dates that a forecast may consider. Knowledge times (`as_of`, `recorded_at`)
  need an explicit offset and may be expressed in UTC.
- Each revision is a **complete replacement schedule**. Supply `effective_from`
  (local date), `recorded_at` (absolute time), `version`, `weekly`, and any applicable
  `cutoff`, `closed_dates` and `resources`. Omitted optional fields use the defaults.
  Keep the same resource names in every revision. Plant identity, zone and the outage
  ledger remain at the calendar level.
- First discard recordings strictly after the observation time. For an effective date,
  use the most recently recorded visible correction. Exact duplicate date/recording
  pairs are invalid. Then select the most recent effective date at or before each
  shift's owner date. An overnight shift retains the earlier revision. A later revision
  cannot overlap that shift. Base hours apply before the first revision.
- An as-known snapshot contains only visible lists, including empty lists. No later
  correction is necessary to reproduce an earlier decision. See [before](../examples/24-before-correction/input.json),
  [after](../examples/25-after-correction/input.json) and [a second recording](../examples/42-corrected-twice/input.json).
- `version` in a window is the base schedule label. Segments and individual receipt
  opportunities identify the applicable revision. `policy_id` covers the complete
  visible policy, including the array order. A reused version label is insufficient
  as a cache key. Use the decision ID to bind inputs, engine, evidence and zone bytes.

## Python API

The following example uses the [resource intersection](../examples/23-resource-intersection/input.json)
packet. Always start with `PlantCalendar.open` so the policy is checked and detached.

```python
import json
from pathlib import Path
from plant_calendars import PlantCalendar

packet = json.loads(Path("examples/23-resource-intersection/input.json").read_bytes())
plant = PlantCalendar.open(packet["calendar"])
window = plant.staffed_between(packet["start"], packet["end"], resources=["dock", "line"])
assert window.staffed_minutes == 30
assert [span.seconds for span in window.intervals] == [900, 900]
receipt = plant.next_receiving(packet["start"], resources=["dock"])
assert receipt.local_time == "2026-01-20T08:15-05:00"
assert receipt.wait_seconds == 900
work = window.consume(1800, resumable=True)
assert plant.rules.local(work[-1].end) == "2026-01-20T09:00-05:00"
```

| API | What to rely on |
|---|---|
| `plant.instant(text)` | One UTC instant or a `TimeError` with code, field and real options. |
| `plant.staffed_between(start, end, resources=...)` | Exact UTC `segments` covering the window, including each gap and reason. `intervals` coalesces adjacent time that counts. No receipt search. |
| `window.by_start_date_seconds` | Positive work grouped by plant shift start date. Minute properties reject fractional minutes. |
| `window.consume(seconds, resumable=...)` | Earliest qualifying pieces inside this finite window. A positive integer is required. No reservation is made. |
| `plant.next_receiving(arrival, resources=..., search_days=...)` | Earliest eligible instant, local reading, shift date, wait in seconds and applicable version. |
| `plant.transit(departure, transit_seconds)` | UTC departure and physical arrival for a confirmed departure. |
| `plant.handoff(departure, destination, transit_seconds=..., receiving_resources=...)` | Elapsed travel, followed by the destination's receiving search. Dispatch authorization is external. |
| `plant.explain(window)` | Local, offset-bearing text view of that plant's intervals. |
| `evaluate(packet)`, `decide(packet)` | Compatible result or full decision with trace, respectively. Use `decide(packet, zones)` for multiple supplied rule sets. |
| `capture`, `save_record`, `verify_record`, `replay`, `compare`, `preview` | Freeze, persist, verify and compare. See [evidence](#keep-the-original-decision). |

`PolicyError` indicates a bad policy. `SearchExhausted` means the receipt horizon or work
window was insufficient. Other malformed values raise `ValueError`. Use UTC instants
for cross-site calls. Do not pass one site's offset-bearing string as the other site's
wall reading.

## JSON operations

Every operation takes a calendar and a start. Only the named fields for each operation
are accepted. `as_of` is optional except when recorded history requires it.

| Operation | Other fields | Result |
|---|---|---|
| `window` (default) | `end`, optional `resources`, `receiving_resources`, `search_days` | Original minute fields including `first_usable`. Rejects sub-minute measurements and receipt instants. |
| `intervals` | `end`, optional `resources` | Elapsed and staffed seconds, per-date seconds and exact local interval pairs. [Example](../examples/34-exact-intervals/input.json) |
| `receiving` | Optional `receiving_resources`, `search_days` | Receipt time, actual wait in seconds, shift date and revision. [Example](../examples/35-dock-seconds/input.json) |
| `work` | `end`, `work_seconds`, Boolean `resumable`, optional `resources` | Consumed pairs and nonworking wait, including time skipped while waiting for a continuous fit. [Example](../examples/29-continuous-inspection/input.json) |
| `handoff` | `destination` (another calendar), integer `transit_seconds` ≥ 0, optional `receiving_resources`, `search_days` | Destination arrival, receipt and dock wait. [Example](../examples/32-plant-transfer/input.json) |

`resources` selects staffing constraints. `receiving_resources` independently selects
receiving constraints. Both default to plant hours. Roles must be declared and unique.
The original minute interface treats invalid readings as modeled `invalid` results.
A bounded miss returns `unavailable` with `search_exhausted` or `insufficient_work_time`.
All modeled results exit 0. Malformed packets, duplicate JSON keys, invalid policies,
damaged records and IO errors return a nonzero exit code with diagnostics on stderr.
The CLI reads only `input.json` for ordinary calculations. It emits one JSON object on
stdout. `--explain` writes the review to stderr.

## Keep the original decision

```python
import json
from pathlib import Path
from plant_calendars import capture, compare, preview, replay

original = json.loads(Path("examples/01-friday-holiday/input.json").read_bytes())
reopened = json.loads(Path("examples/12-holiday-removed/input.json").read_bytes())
record = capture(original)
assert replay(record)["staffed_minutes"] == 90
assert compare(record, reopened)["after"]["staffed_minutes"] == 570
assert preview([record], reopened["calendar"])["outcomes_changed"] == 1
```

- `capture` stores the visible input, format, engine, zone releases, complete TZif bytes,
  result and evidence. Each segment records local labels, UTC bounds, seconds, owning date,
  revision, exclusion reasons and cutoff state. The default provider uses the Python
  `tzdata` distribution on both Windows and Linux. Keep the exact dependency version
  with deployment records. Archived replay does not reload current zone rules.
- `save_record(path, record)` verifies first. It stages a complete file in the parent
  directory, flushes and links it without replacing an existing file. Create the parent
  first on a filesystem supporting hard links. Repeating the identical save is harmless.
  A different decision needs another path. The CLI refuses to save inside an input folder.
- `verify_record` checks structure, engine, hashes and a complete recomputation, including
  explanations. `replay` returns the verified answer. Keep the original engine artifact.
  Version 0.2.0 reads 0.1.0 evidence only when it can reproduce the entire record with
  the original identity. Retain 0.1.0 for older inputs outside the stricter profile.
  A future incompatible version must reject the record or use an explicit migration.
  Hashes detect accidental changes. They do not authenticate the author. Store trusted
  records and their IDs under the caller's retention and access controls.
- `compare` uses the supplied new request and current zone provider by default. It separates
  input, policy, zone source and trace changes. A new release label can change provenance
  even when a zone's bytes happen to match. A time window can move with no total change.
- `preview(records, policy)` substitutes a complete proposed calendar in verified records.
  It reuses the exact archived zone data and each original observation time. No fields
  are inherited from the old policy. Each record must match exactly one plant/zone
  role. Use explicit plant names when two sites share a zone. Duplicates, ambiguous
  targets and damaged records fail the entire preview. A changed version label alone
  does not count as an operational outcome change. To test a later observation cutoff,
  use a new packet and `compare`.

## Review a small change

`amend(policy, change)` returns a detached calendar. The inputs are untouched.
Compare the edit with recorded examples before using the proposal. Keep decisions
with the same base together. This example closes one Monday and checks that the
Tuesday receiving cutoff is still exclusive.

```python
import json
from pathlib import Path
from plant_calendars import amend, capture, preview

base = json.loads(Path("demo/reopen.json").read_bytes())
edit = json.loads(Path("demo/holiday.json").read_bytes())
saved = []
for name in ("12-holiday-removed", "02-exact-cutoff"):
    case = json.loads((Path("examples") / name / "input.json").read_bytes())
    saved.append(capture({**case, "calendar": base}))

proposed = amend(base, edit)
assert proposed["closed_dates"] == ["2026-01-19"]
report = preview(saved, base, change=edit)
assert report["outcomes_changed"] == report["availability_changes"] == 1
assert report["decisions"][0]["after"]["staffed_minutes"] == 90
assert report["decisions"][1]["after"]["first_usable"] == "2026-01-21T08:00-05:00"
```

| Edit field | Effect |
|---|---|
| `close`, `reopen` | Supply lists of local shift-start dates. A repeated date or a conflict with the prior closure state fails. |
| `weekly` | Replace the complete shift list of each named weekday. An empty shift list removes that weekday's hours. |
| `cutoff` | Replace the receiving cutoff. Use JSON null to remove it. |
| `resources` | Replace individual existing resource definitions. Use an empty definition to inherit the plant schedule. Adding names requires a full policy. |
| `outages` | Append one or more complete outage records in a separate edit. Each retains its own recording time or is part of the initial policy. |
| `effective_from`, `recorded_at`, `version` | Together these append a complete revision based on the schedule effective on the given date as known when the correction was recorded. Existing revisions are retained. |

An undated edit can change the base schedule of a calendar without revisions. A
calendar with revisions requires a dated schedule edit. A bare version label is
insufficient. Calendar validation checks the proposal. Clock boundaries are then
resolved for the requested windows. Sampled decisions cannot rule out a mistake on
an untested future date.

With `change`, the visible base must match each saved decision at its own observation
time, including version and array order. The preview includes the original and revised
traces and uses only archived zone rules. `outcomes_changed` counts result-field
changes other than a version label. `availability_changes` counts changes in the
actual staffed UTC spans. A cutoff alone can move a receipt without changing those
spans. A moved shift can change the spans without changing any minute result.
Per-decision `availability_changed` is null when either side has no staffing trace.
Check the reported statuses in those cases. Review never applies or saves a change.

## Extension boundaries

Build plant-specific policy adapters outside the arithmetic. Map an approved overtime
plan to a complete dated schedule, map a known shutdown to an outage, or intersect
operating resources before handing UTC intervals to a scheduler. A caller still owns
qualifications, physical arrival evidence, date-only supplier scoring, inspection
disposition, release quantities, shift premiums, machine contention, reservations and
dispatch order. See the [two callers](../demo/scenario.py) for a local example.
