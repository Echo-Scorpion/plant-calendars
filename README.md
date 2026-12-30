# Plant Calendars

[![Calendar checks](https://github.com/Echo-Scorpion/plant-calendars/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/Echo-Scorpion/plant-calendars/actions/workflows/check.yml)

**A truck arrives on Friday at 15:30. Can the line start on Tuesday at 09:00?**

The dock stopped receiving at 15:00. The plant stayed staffed until 16:00, closed
for the weekend and took Monday off. By Tuesday at 09:00, four dates have passed
and the plant has worked only 90 minutes. A line guard check took 15 of those minutes.
Ten parts arrived, six cleared, eight are needed. **The line is still two pieces short.**

Plant Calendars is an offline Python library and JSON command-line tool for planners,
buyers and developers who need to explain a time calculation. Model shifts in each
plant's named time zone, count elapsed time in UTC, and replay what was known when
a decision was made.

## Run the first calculation

Use CPython 3.13 or 3.14 with pip. From the checkout or unpacked source archive,
create an environment and install the package with the example's time-zone data.
The first install needs a package index or [local wheels](#offline-install).

**Linux or macOS**

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install . "tzdata==2026.6"
python -m plant_calendars examples/01-friday-holiday
```

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install . "tzdata==2026.6"
.\.venv\Scripts\python.exe -m plant_calendars examples/01-friday-holiday
```

The [first packet](examples/01-friday-holiday/input.json) measures the plant only.
The command writes this single JSON object to stdout.

```json
{"status": "ok", "version": "plant-1", "calendar_days": 4, "elapsed_minutes": 5370, "staffed_minutes": 90, "by_start_date": [["2026-01-16", 30], ["2026-01-20", 60]], "first_usable": "2026-01-20T08:00-05:00"}
```

Friday contributes 30 minutes after the receiving cutoff. Tuesday contributes 60.
Receiving reopens at 08:00 Tuesday, 5,310 minutes after arrival. That wait includes
the final 30 minutes on Friday. Adding the wait and staffed time would count them twice.

Use the environment's Python for the remaining examples. On Windows, replace
`python` with `.\.venv\Scripts\python.exe` if the environment is inactive.
The installed `plant-calendars` command and `python -m plant_calendars` accept
the same arguments. The checkout also provides `python app.py`.

## Use the library

```python
import json
from pathlib import Path
from plant_calendars import PlantCalendar

request = json.loads(Path("examples/01-friday-holiday/input.json").read_bytes())
plant = PlantCalendar.open(request["calendar"])
window = plant.staffed_between(request["start"], request["end"])
receipt = plant.next_receiving(request["start"])

assert (window.elapsed_minutes, window.staffed_minutes) == (5370, 90)
assert receipt.local_time == "2026-01-20T08:00-05:00"
assert sum(span.seconds for span in window.intervals) == 5400
print(plant.explain(window))
```

Use `window.consume(1800, resumable=True)` to fit 30 minutes of work into the
window. The [API and policy guide](docs/policy.md) covers exact seconds, outages,
simultaneous resource availability, corrections and transfers between plants.

## What changes if Monday reopens?

Save the original decision, verify it, and compare it with a revised policy.
Choose unused filenames outside the packet directories. `--explain` puts the
timeline on stderr so stdout stays machine-readable.

```sh
python app.py examples/01-friday-holiday --save friday.json
python app.py --replay friday.json --explain
python app.py examples/12-holiday-removed --compare friday.json --explain
python app.py examples/02-exact-cutoff --save cutoff.json
python app.py --preview demo/reopen.json --record friday.json --record cutoff.json --explain
```

Monday adds 480 staffed minutes and moves receiving to Monday at 08:00.
The Tuesday cutoff example keeps its timing. Preview reuses each record's original
clock rules and observation time. Comparison can also evaluate new facts or zone data.
See [reviewing a small edit](docs/policy.md#review-a-small-change) to change one
part of a schedule.

For recurring reviews, keep the [named windows](demo/windows.json) with the
two callers and reuse them for the next edit. From the checkout or source
archive, compare the proposed Monday closure with the open schedule.

```sh
python -m report.impact demo/reopen.json demo/windows.json demo/holiday.json
```

Staffing falls from 570 to 90 minutes. The protected Tuesday cutoff stays
unchanged. The [review command](report/README.md#review-recurring-calendar-edits)
also detects a moved shift with the same number of available minutes.

## Try a repeated hour or a production decision

```sh
python app.py examples/07-two-ones --explain
python app.py examples/08-ambiguous-local --explain
python app.py examples/34-exact-intervals --explain
python -m demo
python -m report.render
```

New York's two 01:30 readings are an hour apart. Omit the offset and the tool
returns `ambiguous_time` with both candidates in the explanation. Case 34 counts
five available seconds around a fixture reset.

The [Lake and River demo](docs/handoff.md) adds line maintenance, inspection and
recorded clearances. Open the generated `report/index.html` offline to switch
between the 09:00 decision, a 09:05 clearance and a later calendar correction.
Inspect the intervals and save the [replay records](report/README.md) for each view.

## Status and limits

**Experimental, engine 0.2.0.** The examples use fictional plants and real IANA
rules. Production adoption is unverified. The project has not demonstrated its
target of a 30% reduction in median recurring maintenance effort.

- The library identifies opportunities. Applications own queueing, reservations,
  supplier scoring, release decisions and dispatch. The demo assumes immediate
  inspection with no queue. No factory or ERP connection is included.
- Use named IANA zones. Ambiguous or missing shift boundaries require a policy
  correction. Receiving searches default to 14 additional shift dates.
- The minute profile rejects lossy rounding. Use the seconds operations for finer
  work. Fractions of a second are unsupported.
- Replay needs trusted records and a compatible engine. Records contain the inputs
  and time-zone data in plain form. Their checksums cannot establish authorship.

## Offline install

Bring the [locally built wheel](docs/verification.md#verify-the-distribution) and
the pinned `tzdata` wheel to an isolated environment with pip. Adjust the two
directories to match your files. The second command should print `2026f`.

```sh
python -m pip install --no-index --find-links work/wheels dist/plant_calendars-0.2.0-py3-none-any.whl "tzdata==2026.6"
python -I -c "from plant_calendars import ZoneRules; print(ZoneRules.installed('America/New_York').release)"
```

Bring a packet directory containing `input.json` for a fresh calculation. A second
installed machine can replay a saved decision with just the record. Examples,
caller code and the report generator are in the source archive.

## Check the project

```sh
python verify.py
python verify.py --run python app.py
python -m unittest discover -v
```

The first command checks structure only. The second runs all 45 cases on fresh
copies. See the [contract](SPEC.md), [worked answers](docs/cases.md),
[build and test guide](docs/verification.md) and [troubleshooting](docs/troubleshooting.md).

[Contributing](CONTRIBUTING.md) · [Community guidelines](CODE_OF_CONDUCT.md) ·
[Security](SECURITY.md) · [Apache-2.0](LICENSE) · [Notice](NOTICE) ·
[Third-party material](THIRD_PARTY.md)
