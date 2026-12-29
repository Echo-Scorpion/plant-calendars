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
