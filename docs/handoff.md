# Can the line start on Tuesday?

Run `python -m demo` from the checkout with the pinned environment. Both sites are
fictional. No ERP, database, shared event service or network connection is involved.

## The Lake decision

[Lake](../demo/coordination.json) uses America/New_York. The Friday delivery is on
its contractual due date under this buyer’s date-only rule. The 15:00 cutoff still
prevents an immediate receipt.

| Local time | Evidence and consequence |
|---|---|
| Fri Jan 16, 15:30 | Ten parts arrive, eight are required. Friday still contributes 30 staffed minutes. |
| Mon Jan 19 | The recorded holiday cancels the 08:00–16:00 shift. |
| Tue Jan 20, 08:00 | First receiving opportunity. With no queue, 1,800 staffed inspection seconds could finish at 08:30. |
| 08:02 | The dock records the physical receipt of ten at 08:00. The scheduled opportunity alone cannot confirm receipt. |
| 08:29:58 | The machine becomes free. |
| 08:30–08:45 | Scheduled maintenance removes 900 eligible seconds. Quality records an effective 08:30 clearance of six pieces at 08:31. |
| 08:45:02 | Kit check completes. Under the immediate-clearance assumption this is the earliest line opportunity. Two eligible seconds before maintenance and two after it count as kit waiting. |
| 09:00 | 90 staffed minutes include 75 line minutes. Only six pieces have recorded clearance, so the required eight are still **two short**. A start cannot be confirmed. |
| 09:05 | Another four-piece clearance, effective at 08:50, is recorded. This later view supports an 08:50 opportunity. It cannot change the evidence available at 09:00. |
| Wed Jan 21, 12:00 UTC | A recorded correction restores Monday’s shift. Restated totals are 570 staffed and 555 line minutes. The original observation still replays at 90 and 75. |

An evidenced opportunity does not show that an operation ran. The demo assumes one
machine, one checked kit and no competition. A scheduler must still allocate the work.
The buyer counts only quantities with both receipt and clearance evidence. If a receipt
is recorded later than the observation, a clearance remains visible but cannot make those
pieces usable. The buyer reports contradictory quantities as errors.
For replay the caller archive binds its quantities, visible releases, inspection assumption,
machine and kit observations to a calendar record. The test changes the live input and
disables the current provider before checking the saved decision.

## Check a full handoff offline

The installed CLI accepts a calendar decision such as `lake-0.json`. A full
handoff also needs the two callers' logic to check quantities and release evidence.
Copy the complete [demo directory](../demo/) from the source archive to an empty
working directory. Place the trusted full handoff beside that directory under
the name `lake-0-handoff.json`. Use the [installed environment](../README.md#offline-install)
and run this command from the directory containing both.

```sh
python -c "from demo.scenario import reopen; from plant_calendars.cli import read_json; from pathlib import Path; print(reopen(read_json(Path('lake-0-handoff.json'))))"
```

The first observation should include `staffed_seconds` of 5400, `machine_seconds`
of 4500, `short` of 2 and no confirmed line time. From the source root,
`python -m report.check lake-0-handoff.json` prints a shorter summary. The
[offline report](../report/README.md) generates both kinds of record. For an older
example, use `demo/lake-0.1.0.json` as the full handoff.

## A second plant

[River](../demo/river.json) uses America/Chicago and a 07:30–15:30 shift. A Friday
15:00 arrival is at the exclusive cutoff. Monday is open. Receipt at 07:30 allows
inspection to finish at 08:00. Twelve required pieces have recorded clearance at 08:02.
A ten-minute interruption ends at 08:20, and the kit is checked two seconds later. The
caller can establish an opportunity at 08:20:02. Friday contributes 30 minutes, Monday
90. The machine has 110 eligible minutes and four eligible seconds of kit waiting.
The same two caller functions run without a plant-specific arithmetic branch.

## Two forecast errors

The [sensitivity calculation](../demo/scenario.py) keeps one known schedule, the same
machine and kit, sufficient delivered quantity, 30 minutes of immediate resumable service
and no queue. Neither forecast creates a quality release.

| Expected → actual arrival | Arrival error | Receipt error | Conditional line error |
|---|---:|---:|---:|
| Tuesday 08:00 → 08:05 | +5 min | +5 min | 0 min. The kit still governs. |
| Tuesday 14:59 → 15:00 | +1 min | +1,021 min | +1,021 min. Tuesday 15:29 moves to Wednesday 08:30. |

A falsely early forecast is possible in the second case. If the forecast horizon ends
before the revised opportunity, the error is unknown. These examples do not estimate
actual forecast accuracy, queue delays or supplier reliability.

## Optional integrations

| Boundary | Share | Keep with the caller |
|---|---|---|
| Supplier assessment | The observed arrival instant, receiving time and relevant policy ID | Which date satisfies the contract, scoring, cleared quantities and evidence of acceptance |
| Production timer | Exact UTC intervals, revision and exclusion reasons | Kit checks, machine assignment, queueing, deadlines, interruption and dispatch |
| Change impact | Effective and recorded instants plus the original decision ID | Which part revision is required, which quantities can substitute and when a release is valid |
| Replay | Immutable evidence and a separately checked expected result | Event ordering, source retention, authorization and downstream adoption |

A useful additional test is [one piece arriving at Wednesday cutoff](../tests/test_decision_handoff.py).
An inspection forecast moves to Thursday 08:30. Friday still has one piece open even
when the first piece is released. Moving Wednesday’s cutoff changes the forecast, without
manufacturing a second release.

For a later independent comparison, pass only a fictional policy and input, an observation
cutoff, the expected answer and the relevant caller facts. Compare the timing and
quantity decisions separately. No peer package is required, and a downstream application
retains its own adoption and release decision.
