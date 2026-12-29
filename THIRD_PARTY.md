# Third-party material and example data

## Time zones

The library loads compiled IANA rules from the separately installed
[Python tzdata package](https://pypi.org/project/tzdata/2026.6/).
The reproducible examples use 2026.6 (IANA 2026f). The
[comparison check](docs/verification.md#test-a-real-change-to-the-time-zone-rules)
reads [2025.3](https://pypi.org/project/tzdata/2025.3/) (2025c) without installing it.
Neither provider wheel is included.

The [Lake compatibility fixture](demo/lake-0.1.0.json) was captured with engine
0.1.0. Its one embedded TZif file is an unmodified copy of
`tzdata/zoneinfo/America/New_York` from the 2026.6 wheel, encoded in Base64.
The SHA-256 of the decoded bytes is
`d7f2206b3a45989fc9ad63d558922532fa7352280d5f87176bf1db79cb1d1fa9`.
The offline report generator also embeds the selected provider's zone bytes
in its replay records. No Python code from tzdata is vendored.

The [IANA database license](https://data.iana.org/time-zones/tzdb/LICENSE)
describes the public-domain data and exceptions. The Python distribution uses
[Apache-2.0](LICENSE). Its original [copyright and license notice](LICENSE.tzdata)
is included with both Plant Calendars archives.

## Examples

All plant schedules, deliveries, resource events and quantities here are
synthetic examples created for this project. They use real geographic time-zone
identifiers. The 45 [worked cases](docs/cases.md) pair each input with its
independently specified result and arithmetic. Run `python verify.py --run python app.py`
to reproduce them. The [two-plant handoff](docs/handoff.md) explains the
additional business assumptions behind `python -m demo`.
