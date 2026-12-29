# Plant calendars and receiving cutoffs

The same clock interval can represent four calendar dates crossed, 89½ elapsed hours, 90 staffed minutes and one next receiving opportunity. Keep all four answers available. These operating rules describe the original minute profile for a fictional plant. See the [policy guide](docs/policy.md) for exact seconds, resources, effective dates and additional operations.

## Inputs and instants

Each `input.json` contains a `calendar`, `start` and `end`. The two timestamps use local wall time at minute precision and usually include a numeric UTC offset. Use the supplied `zone`. Resolve each endpoint independently, start first. Interpret the interval as start inclusive and end exclusive. Equal endpoints form an empty window.

Use [zoneinfo](https://docs.python.org/3.13/library/zoneinfo.html) or an equivalent maintained IANA time-zone implementation. For a local reading, try both possible folds and round-trip each candidate through UTC back into the plant zone. Retain unique instants that restore the exact wall time.

- No candidates means `nonexistent_time`.
- If an offset was supplied, it must select a real candidate at that location. Otherwise report `invalid_offset`.
- If no offset was supplied, two distinct candidates mean `ambiguous_time`. One candidate is accepted.

A rejected endpoint yields only `status = invalid`, `code` and `field` (`start` or `end`). For valid times do subtraction, ordering and intersection on the **UTC timeline**. A spring shift can lose an hour and an autumn shift can repeat one. All supplied shift boundaries and cutoff times are unambiguous. Reject invalid calendar definitions separately.

## Shift ownership and duration

- `version` identifies the policy. `weekly` maps lowercase weekday names `mon` through `sun` to zero or more nonoverlapping pairs of local HH:MM strings. A missing date’s weekday has no shift.
- The shift belongs to its local starting date. An end clock earlier than the start falls on the following day. Equal shift clocks are outside this profile. `closed_dates` cancels shifts starting on those dates. A closure on Saturday leaves Friday’s overnight shift intact.
- Include shifts from the day before the interval when testing overlap. Sum only positive intersections. Two shifts separated by lunch on the same starting date share one total.
- `calendar_days` is the difference between endpoint local dates. `elapsed_minutes` is the physical duration. `staffed_minutes` is the sum of intersections. `by_start_date` lists `[date, minutes]` pairs with positive time in ascending date order. The total must agree with staffed minutes.

## First usable receipt time

Treat `start` as the arrival. Find the first on-shift minute at or after it. The optional `cutoff` is a local clock on each starting date, exclusive for receiving. At the cutoff, that day can no longer receive. A null cutoff permits receipt throughout the shift. The supplied overnight calendars have no receiving cutoff. The cutoff does not shorten staffed time.

Search beyond `end` as needed. The examples guarantee a suitable shift within the next 14 dates. Bound searches and report exhaustion explicitly on more general calendars. Emit `first_usable` in local time with an offset, such as `2026-01-20T08:00-05:00`. Successful answers include `status = ok`, calendar `version` and the five fields described above.

## Worked examples and setup

The Friday 15:30 arrival is after cutoff. Monday is closed. The window through Tuesday 09:00 contains 30 staffed minutes on Friday plus 60 on Tuesday, across 5,370 elapsed minutes. The next usable time is Tuesday 08:00. Removing the closure changes both staffing and receiving time. On the repeated autumn hour, 01:30 with offset −04:00 to 01:30 with offset −05:00 lasts 60 minutes.

Check the interpreter that will run the library.

```powershell
python -c "from plant_calendars import ZoneRules; print(ZoneRules.installed('America/New_York').release)"
```

The local provider uses the Python `tzdata` distribution for reproducible IANA rules on every platform. A local example for Windows is below. The package installation step requires an available package source. The file checker itself has no such dependency. [Offline installation](README.md#offline-install) uses locally supplied wheels.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install . "tzdata==2026.6"
.\.venv\Scripts\python.exe -c "from plant_calendars import ZoneRules; print(ZoneRules.installed('America/New_York').release)"
```

Record the calendar version and time-zone data source used in the demonstration. Keep minute-based calculations separate from date-only supplier metrics.

## CLI and acceptance checks

The command `python app.py` takes one directory argument, which may be an absolute path containing spaces. Read only that packet’s input files. The directory name is arbitrary. Preserve its contents and send exactly one UTF-8 JSON object to stdout. Send ordinary diagnostics to stderr. Return zero for every specified outcome, including review findings, failures within a simulated system and modeled invalid inputs. Use a nonzero status with a clear message for structural or runtime errors outside the profile.

From the library root, `python verify.py --run python app.py` runs the implementation on fresh copies of all 14 original inputs and every [additional case](docs/cases.md). The checker compares key presence, JSON types, values and array order. Object key order and whitespace do not matter. Each tiny example has a 30-second timeout. `python verify.py` by itself checks readability only. The [project checks](README.md#check-the-project) list the suggested commands.

A separate test should cover this change. Split a staffed interval exactly at a shift boundary, then add both halves. Their staffed minutes must equal the original total. Move the cutoff one minute and verify that staffing stays unchanged.
