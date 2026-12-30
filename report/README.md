# Tuesday line review

From the checkout or source archive, [install the pinned dependencies](../docs/verification.md)
and run `python -m report.render` to generate `report/index.html` from fictional data.

Open that HTML file in a browser. No server, account or connection
is required. Choose **Planning cutoff**, **Clearance recorded** or **Calendar corrected**.
Use the arrow keys on the observation control. Expand the interval table to see the
reasons, save a line record or save both callers’ evidence.

All views use the same Friday–Tuesday window. The observation time controls what can be
known. At 09:00, the line has 75 available minutes but two pieces lack clearance. The
09:05 entry supports an 08:50 opportunity. The Wednesday correction restores Monday
and moves the forecast for an immediate inspection. It does not backdate Tuesday’s
physical receipt or authorize a start. See the [worked handoff](../docs/handoff.md).

The page shows the `plant-calendars` command for an installed, active environment.
From the source root, the module commands below also work with just the pinned
development dependencies. Use the environment's Python and replace the sample
names with the downloaded paths.

```sh
python -m plant_calendars --replay lake-0.json --explain
python -m report.check lake-0-handoff.json
```

The line record's `staffed_minutes` is scoped to the line. The full record verifies
the line plus purchasing and production. It should show 5,400 plant seconds, 4,500 line
seconds and two pieces short in the first view. Each record contains the zone rules
and evidence visible by that observation. Use trusted files and compare their IDs to
your retained originals. Checksums alone do not authenticate an author.

## Review recurring calendar edits

From the checkout or source archive, list the [windows to check](../demo/windows.json)
once. Keep one [base policy](../demo/reopen.json) for all of them. Pass a
different [amendment](../demo/holiday.json) for each proposal. No records,
temporary files or browser are needed.

```sh
python -m report.impact demo/reopen.json demo/windows.json demo/holiday.json
python -m report.impact demo/reopen.json demo/windows.json demo/holiday.json --json
```

The shipment loses Monday’s 480 minutes. Friday’s 30 and Tuesday’s 60 remain.
Receipt moves from Monday to Tuesday at 08:00, increasing wait from 3,870 to
5,310 minutes. The protected Tuesday 15:00 arrival still waits 1,020 minutes
until Wednesday. The cutoff leaves 60 staffed minutes on Tuesday.

Each entry in `windows` names a [minute request](../docs/policy.md#json-operations)
with its own start, end, resources and optional observation cutoff. Omit the
calendar from each request. Use `protect` to list neighbors whose operational
timing must stay the same. Identical requests share one calculation and list
all caller names. Different scopes and observation cutoffs stay separate.

| Exit | Meaning |
|---|---|
| 0 | All comparisons ran and every protected timing stayed the same. |
| 1 | A protected result or actual staffed UTC interval changed. Review the named windows. |
| 2 | Invalid input or no comparable answer. Correct the named reading, policy or search horizon before relying on the review. |

An edit can change the version label or explanation without moving a time.
The guard ignores those changes alone. It catches an hour of line time moving
from 08:00–09:00 to 09:00–10:00 even when both totals and the receipt agree.
The short report shows the proposed owners and the old and new slots for an
equal-duration move. Use `--json` for both full traces and decision identifiers.
Neither command applies the edit or grants clearance.

In a script, check the exit status or read `protected_changes` in the JSON.
`outcomes_changed` counts changes to result fields other than the version.
It can be zero when the available intervals move. `availability_changes`
counts those interval changes. Counts refer to distinct requests, while
`protected_changes` lists the affected protected names.

This review calculates both sides with the installed zone data. To check an
actual past promise, use the [saved-record workflow](../docs/policy.md#keep-the-original-decision).

### Keep an existing line closure

An [amendment](../docs/policy.md#review-a-small-change) replaces each named
resource definition in full. Start with the [line holiday](../examples/36-line-holiday/input.json).
Give the dock the plant schedule. Move an ordinary Tuesday's 45 minutes
earlier and protect the previous Tuesday's line closure and the dock.

```python
import json
from pathlib import Path
from report.impact import review

case = json.loads(Path("examples/36-line-holiday/input.json").read_bytes())
base = case["calendar"]
base["resources"]["dock"] = {}
line = base["resources"]["line"]
work = {"start": "2026-01-27T08:00", "end": "2026-01-27T09:00",
        "resources": ["line"], "receiving_resources": ["dock"]}
windows = {
    "line": work,
    "shutdown": {**work, "start": case["start"], "end": case["end"]},
    "dock": {**work, "resources": ["dock"]},
}
plan = {"windows": windows, "protect": ["shutdown", "dock"]}
hours = {**line["weekly"], "tue": [["08:00", "08:45"]]}

lost = review(base, plan, {"resources": {"line": {"weekly": hours}}})
assert lost["protected_changes"] == ["shutdown"]
kept = review(base, plan, {"resources": {"line": {**line, "weekly": hours}}})
assert kept["protected_changes"] == []
assert kept["availability_changes"] == 1
```

The first proposal omits the existing closed dates. It would turn zero line
minutes into 45 on January 20. The second copies the resource first and keeps
the closure. On January 27 the opportunity moves from 08:15–09:00 to
08:00–08:45. The dock retains all 60 minutes. Include every exception you
need to protect in the review plan. Unlisted windows are outside this check.

## Rebuild and verify

The source archive includes the generator and templates. The wheel contains only the library,
its command-line entry point and package metadata.
The report uses the [fictional Lake inputs](../demo/coordination.json), the demo callers
and inline styles and scripts. The core CLI and library have no browser dependency.
Use the [pinned provider](../docs/verification.md) to recreate the same report and IDs.

```sh
python -m report.render
python -m report.verify
```

The render step rewrites only `report/index.html`. The verifier reads it back, checks
the underlying decisions and rejects a mismatch between the two kinds of record.

## Transfer through two repeated hours

Run `python -m report.fold` or copy [fold.py](fold.py) alone to a clean directory
and run `python -I fold.py` with the installed package. These fictional night shifts
are separate from Tuesday’s example. Lake and River each set clocks back on
November 1, 2026. The two 01:30 readings at Lake correspond to 05:30 and 06:30 UTC.
One hour of transit puts both arrivals at 01:30 at River, first with offset −05:00,
then with offset −06:00. A departure without the offset needs clarification.

| Observation | First arrival, 06:30 UTC | Second arrival, 07:30 UTC |
|---|---|---|
| 14:59:59 UTC | A scanner reset leaves 3 seconds to wait. A 30-minute inspection could finish at 01:00:03−06:00. | No wait. Inspection could finish at 02:00−06:00. |
| 15:00:00 UTC | A late report moves the dock opening to 07:40 UTC. Wait 4,200 seconds. | The same opening gives a 600-second wait. |

The late report describes an 80-minute power interruption from 06:20 to 07:40 UTC.
The scanner reset is entirely inside it. The plant’s Saturday shift runs 22:00–04:00
and owns all seven elapsed hours despite the Sunday closure. The dock staffed
23:30–03:00 has 4½ hours. Subtracting only the reset leaves 16,195 seconds.
Subtracting the interruption once leaves 11,400. Both revised service estimates
finish at 02:10−06:00. Neither proves inspection or release. All four observations
must replay separately.

## Check 2026 clock changes

```sh
python -m report.zones
```

The optional [survey](zones.py) reads each key in the installed provider's zone index.
It samples UTC offsets daily through 2026 and bisects detected changes to the second.
Around each such instant it uses an eight-hour physical shift and removes a five-second
reset spanning the change. The independent expectation is 14,398 eligible seconds
before the change and 14,397 after it. The line must reopen exactly three seconds after
the clock change, and the unaffected dock must remain available.

The survey also checks explicitly offset observations, wrong offsets, unresolved
repeated and missing readings, invalid schedule boundaries and full record replay.
The observations and engine use the same IANA data. This tests the interpretation of
those rules. It cannot establish their accuracy for any plant. Names include aliases,
and daily sampling could miss two cancelling transitions within one day. The results
apply only to the surveyed year and provider.

## Change one weekday without dropping closures

When a line already has its own schedule, keep the policy and named windows
from [the closure example](#keep-an-existing-line-closure). From the checkout
or source archive, use the following call for each proposed shift change.

```python
from report.weekday import review_weekday
from report.impact import summary

result = review_weekday(base, plan, "line", "tue", [["08:00", "08:45"]])
print(summary(result))
assert result["protected_changes"] == []
assert result["availability_changes"] == 1
line_window = next(row for row in result["decisions"] if "line" in row["names"])
slots = [(s["start"], s["end"]) for s in line_window["after_trace"]["staffing"]
         if not s["exclusions"]]
assert slots == [("2026-01-27T08:00-05:00", "2026-01-27T08:45-05:00")]
```

The new slot is 08:00–08:45 on January 27. The earlier closure stays at zero
and the dock retains 60 minutes. Check the actual slot in the report.
A different 45-minute shift could also leave the protected windows unchanged.
Run `python -m unittest -v tests.test_weekday` for an example with a second
weekday and another closed date outside the displayed windows.

Pass the **complete list of shifts for that weekday**. Use two pairs for a
split shift, or `[]` to remove that weekday's hours. Each call draws the
other days and closed dates from the supplied calendar. Pass the current
policy on every call. The helper only compares proposals and never saves one.
Include a staffing window spanning the old and new hours on a normal
occurrence of the edited weekday. A plan showing only Wednesdays or closed
Tuesdays could miss a Tuesday edit entirely. Totals can also match when
two proposed shifts use different slots. Check the intervals as shown above.

A resource that inherits plant hours needs an explicit schedule before using
this shortcut. Use a [dated amendment](../docs/policy.md#review-a-small-change)
for calendars with schedule revisions.
