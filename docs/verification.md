# Verification and local builds

Run these commands from the project root with an isolated Python 3.13 or 3.14 environment.
In `--run python app.py`, the bare `python` uses the checker's own interpreter,
including its virtual environment. Pass an explicit path to test another interpreter
or console command. The development requirements
pin the provider to `tzdata==2026.6` (IANA 2026f). The library can also run with an older
supported provider, so record the provider actually used in each fresh calculation.

## Local checks

Create a virtual environment with `python -m venv .venv`. Activate it with
`. .venv/bin/activate` on Linux or `.\.venv\Scripts\Activate.ps1` in PowerShell.
The development lock includes the build backend, lint tool and platform dependencies.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements-dev.txt
python -m ruff check plant_calendars demo tests tools report app.py verify.py
python verify.py
python verify.py --run python app.py
python -m unittest discover -v
python -m demo
python -m report.render
python -m report.verify
python -m report.fold
```

- The 14 original and 31 additional [answers](cases.md) are hand-specified. The checker
  runs the CLI in a separate process for every example, using a fresh copy under a
  path with spaces. A structural check alone cannot verify a calculation.
- Unit tests also check partition conservation, invalid times, a half-hour clock change,
  second-level decisions, prior-day ownership, correction ordering, input preservation,
  retry safety, digest mismatch and provider-independent replay. The differential suite
  uses independent UTC-minute membership and explicit sets of seconds.
- The demo reopens both caller records. At Lake there are 5,400 staffed and 4,500
  machine-eligible seconds. A checked kit spans two eligible seconds on each side of
  maintenance. At River, 30 Friday minutes plus 90 Monday minutes give 120 staffed,
  with 110 left for the line. See [the handoff](handoff.md).
- Documentation tests execute the Python blocks, check the JSON example, replay the
  CLI sequence using temporary paths, and verify the local links and case index.
- The [offline report](../report/README.md) checks all six embedded downloads.
  The fold example checks four timed transfers and an unresolved departure.
  The optional `python -m report.zones` scans the 2026 IANA catalog for clock
  changes. Daily samples can miss two offset changes that cancel within one day.

## Test a real change to the time-zone rules

With the pinned development provider active, obtain the older data wheel once from the
package index or a local mirror. Copy it into the wheel directory for offline use.

```sh
python -m pip download --no-deps --only-binary=:all: --require-hashes -d work/wheels -r requirements-tzdata-old.txt
python -m tools.check_zones work/wheels/tzdata-2025.3-py2.py3-none-any.whl
```

The verifier checks the old wheel's SHA-256, reads its TZif data directly and leaves the
installed provider alone. It captures each request under 2025c, changes a shift-start
closure, recalculates with 2026f, closes the older provider, and verifies the complete
saved result and trace. A separate [Havana counterexample](../demo/havana/input.json)
isolates a real rule change. The old rules repeat an hour on the night of October 31,
2026. The same 23:30–02:30 request yields 240 minutes under 2025c and 180 under 2026f.
Replaying the old evidence must still give 240. The two consumer records also have to
reopen after their input calendars change.

In case 44, cancelling the earlier shift exposes an invalid 02:30 boundary when
accounting for the wait. The verifier first requires a policy error. It then supplies
an explicit 03:30 replacement for that later shift and compares again. The original
one-second decision must still replay. There is no automatic forward adjustment.

The [previous engine fixture](../demo/lake-0.1.0.json) is a frozen Lake decision
produced by 0.1.0. The [compatibility test](../tests/test_archive.py) checks the
original identifier and caller facts with current time-zone lookup disabled.
Capturing the same input under 0.2.0 must produce a distinct identity.

## Verify the distribution

Prepare the current runtime wheel, then build and exercise the local artifacts. The
checked package path does not need network access once the build dependencies and
wheel directory are available.

```sh
python -m pip download --no-deps --only-binary=:all: --require-hashes -d work/wheels -r requirements-tzdata.txt
python tools/check_package.py --wheels work/wheels --repeat --out dist
```

The verifier stages the public sources without unlisted files. It builds a
source archive, validates its members, normalizes archive timestamps and ownership, and
builds the wheel from that actual archive. A fixed source epoch and LF source files keep
repeated builds comparable. The wheel file list, module bytes, license files, metadata, RECORD digests and sizes
must all match. `--repeat` requires two independent builds under the same toolchain to match
byte for byte. Cross-platform equality of compressed bytes is a separate question.

A new isolated environment installs the wheel with the pinned dependency. The verifier
checks the import path and dependencies and runs the [offline install](../README.md#offline-install)
example with a single packet. It replays the saved decision from another process with
only that record. Then it adds the demo callers and checks a full handoff. Finally
it runs the unit suite, exercises the installed console command on all packets and
runs the fictional callers in a separate directory without a calendar source tree.
Only after these checks does it retain the wheel and source archive. If an output name
exists with different content, select another directory. No publication is performed.

## Hosted checks and evidence limits

[Calendar checks](https://github.com/Echo-Scorpion/plant-calendars/actions/workflows/check.yml)
runs on pushes to main, pull requests and manual dispatch. Jobs are skipped while
the repository is private. It pairs Ubuntu 24.04 with Python 3.13 and Windows with
Python 3.14. The catalog survey runs on Linux. Each job tests the checkout and the
installed wheel. The workflow has read-only access and publishes no packages.

All plant examples are synthetic. Matching the fixtures establishes the results
for those inputs only. It cannot validate an actual plant's policies, every historical
clock transition or the maintenance cost of an integration.
