# How to check the answers

The expected JSON is independent of the calculation engine. Each link pairs a fictional
request with the exact result. All intervals include their start and exclude their end.
To inspect a single record, use `python verify.py --show 07-two-ones`. To execute it with a
timeline, use `python app.py examples/07-two-ones --explain`.

## Original contract

| Input | Expected | Independent calculation |
|---|---|---|
| [01-friday-holiday](../examples/01-friday-holiday/input.json) | [JSON](../expected/01-friday-holiday.json) | Friday 15:30 to Tuesday 09:00 spans 89½ hours and four local dates crossed. Friday contributes 30 minutes after cutoff. The weekend and a closed Monday leave 60 on Tuesday. Receipt starts Tuesday at 08:00. |
| [02-exact-cutoff](../examples/02-exact-cutoff/input.json) | [JSON](../expected/02-exact-cutoff.json) | The 15:00 cutoff is exclusive. The hour to 16:00 still counts. Receipt waits for Wednesday 08:00. |
| [03-one-minute-earlier](../examples/03-one-minute-earlier/input.json) | [JSON](../expected/03-one-minute-earlier.json) | Moving arrival to 14:59 admits the load immediately. Staffing through 16:00 is 61 minutes. |
| [04-overnight](../examples/04-overnight/input.json) | [JSON](../expected/04-overnight.json) | Friday owns 22:00–06:00. Saturday’s closure cancels only Saturday starts. 01:00–06:00 contributes 300 of 360 minutes. |
| [05-spring-forward](../examples/05-spring-forward/input.json) | [JSON](../expected/05-spring-forward.json) | 00:00−05:00 to 04:00−04:00 is 05:00–08:00 UTC, or 180 minutes. |
| [06-fall-back](../examples/06-fall-back/input.json) | [JSON](../expected/06-fall-back.json) | 00:00−04:00 to 04:00−05:00 is 04:00–09:00 UTC, or 300 minutes. |
| [07-two-ones](../examples/07-two-ones/input.json) | [JSON](../expected/07-two-ones.json) | The first 01:30 is 05:30 UTC and the second is 06:30 UTC. The date is unchanged, with 60 elapsed and staffed minutes. |
| [08-ambiguous-local](../examples/08-ambiguous-local/input.json) | [JSON](../expected/08-ambiguous-local.json) | 01:30 without an offset maps to both instants in case 07. Reject the start. |
| [09-missing-hour](../examples/09-missing-hour/input.json) | [JSON](../expected/09-missing-hour.json) | 02:30 on the spring transition maps to neither instant. Reject the start. |
| [10-impossible-offset](../examples/10-impossible-offset/input.json) | [JSON](../expected/10-impossible-offset.json) | 03:30 exists with −04:00 only. A claimed −05:00 cannot describe that observation. |
| [11-split-shift](../examples/11-split-shift/input.json) | [JSON](../expected/11-split-shift.json) | 11:45–12:00 and 13:00–13:45 contribute 15 + 45. Lunch removes 60 of the 120 elapsed minutes. |
| [12-holiday-removed](../examples/12-holiday-removed/input.json) | [JSON](../expected/12-holiday-removed.json) | Restoring Monday adds 8 × 60 to case 01. There are 570 staffed minutes. Receipt moves to Monday 08:00. |
| [13-empty-window](../examples/13-empty-window/input.json) | [JSON](../expected/13-empty-window.json) | Equal 16:00 endpoints enclose no time. A receipt at closing waits until Wednesday 08:00. |
| [14-between-shifts](../examples/14-between-shifts/input.json) | [JSON](../expected/14-between-shifts.json) | 12:10–13:00 is 50 minutes off shift. The remaining 45 are staffed, beginning with receipt at 13:00. |

## Extensions and boundary checks

| Input | Expected | Independent calculation |
|---|---|---|
| [15-one-minute-window](../examples/15-one-minute-window/input.json) | [JSON](../expected/15-one-minute-window.json) | 08:00–08:01 admits only the first minute. Arrival at 08:01 leaves one working minute in the query and must wait until Wednesday for receipt. |
| [16-search-exhausted](../examples/16-search-exhausted/input.json) | [JSON](../expected/16-search-exhausted.json) | There are no shifts on any date in the bounded search. No timestamp can be promised. |
| [17-ambiguous-end](../examples/17-ambiguous-end/input.json) | [JSON](../expected/17-ambiguous-end.json) | Midnight is valid. The unqualified end 01:30 is repeated, so report the end. |
| [18-both-invalid](../examples/18-both-invalid/input.json) | [JSON](../expected/18-both-invalid.json) | 02:15 in the spring gap is impossible even with an offset. It is checked before the ambiguous end. |
| [19-half-hour-fold](../examples/19-half-hour-fold/input.json) | [JSON](../expected/19-half-hour-fold.json) | Lord Howe’s two 01:45 labels have +11:00 and +10:30 offsets. The two instants are 30 minutes apart. |
| [20-emergency-overnight](../examples/20-emergency-overnight/input.json) | [JSON](../expected/20-emergency-overnight.json) | An actual shutdown from 02:00 to 03:00 removes 60 of case 04’s 300 minutes, leaving 240. |
| [21-line-maintenance](../examples/21-line-maintenance/input.json) | [JSON](../expected/21-line-maintenance.json) | The line loses Tuesday 08:30–08:45. Friday 30 + Tuesday 30 + 15 = 75. The dock can still receive at 08:00. |
| [22-overlapping-closures](../examples/22-overlapping-closures/input.json) | [JSON](../expected/22-overlapping-closures.json) | 08:30–08:45 and 08:40–08:50 form one 20-minute interruption. Sixty minus 20 is 40. |
| [23-resource-intersection](../examples/23-resource-intersection/input.json) | [JSON](../expected/23-resource-intersection.json) | The dock opens at 08:15. With the line interruption, only 08:15–08:30 and 08:45–09:00 remain. Receipt needs only the dock. |
| [24-before-correction](../examples/24-before-correction/input.json) | [JSON](../expected/24-before-correction.json) | On January 20 the January 21 correction is unknown. The original Monday shift still contributes 480. Total 570, receipt Monday. |
| [25-after-correction](../examples/25-after-correction/input.json) | [JSON](../expected/25-after-correction.json) | At the instant the closure is recorded, the effective Monday schedule loses 480. Total 90, receipt Tuesday. |
| [26-effective-shift](../examples/26-effective-shift/input.json) | [JSON](../expected/26-effective-shift.json) | Monday 15:30–16:00 uses the old schedule. Tuesday 08:30–09:00 uses the new one. 30 + 30 = 60 of 1,050 elapsed minutes. Monday cutoff has passed. |
| [27-recorded-shutdown](../examples/27-recorded-shutdown/input.json) | [JSON](../expected/27-recorded-shutdown.json) | The known emergency covers 08:00–08:13. Forty-seven minutes remain and receipt starts exactly at 08:13. |
| [28-resume-at-lunch](../examples/28-resume-at-lunch/input.json) | [JSON](../expected/28-resume-at-lunch.json) | Pause 30 minutes of inspection after the first 15, wait 3,600 seconds, and finish the remaining 15 at 13:15. |
| [29-continuous-inspection](../examples/29-continuous-inspection/input.json) | [JSON](../expected/29-continuous-inspection.json) | The first 15 minutes cannot hold the entire job. Wait 75 minutes (4,500 seconds) and work 13:00–13:30. |
| [30-no-fit](../examples/30-no-fit/input.json) | [JSON](../expected/30-no-fit.json) | Before 13:15 there are two separate 15-minute slots. A continuous 30-minute job has no fit. |
| [31-checked-seconds](../examples/31-checked-seconds/input.json) | [JSON](../expected/31-checked-seconds.json) | Seven resumable seconds need four before lunch and three after. Finish at 13:00:03 with 3,600 seconds of waiting. |
| [32-plant-transfer](../examples/32-plant-transfer/input.json) | [JSON](../expected/32-plant-transfer.json) | 08:00 New York = 13:00 UTC. Add 30 minutes. Arrival in Chicago is 07:30. Its dock opens 1,800 seconds later. |
| [33-transit-across-fall](../examples/33-transit-across-fall/input.json) | [JSON](../expected/33-transit-across-fall.json) | 01:30−04:00 is 05:30 UTC. Two hours later, Chicago reads 01:30−06:00 and receives immediately. |
| [34-exact-intervals](../examples/34-exact-intervals/input.json) | [JSON](../expected/34-exact-intervals.json) | Twelve seconds contain a seven-second reset from second 2 to second 9. The two available pieces have lengths 2 and 3. |
| [35-dock-seconds](../examples/35-dock-seconds/input.json) | [JSON](../expected/35-dock-seconds.json) | An alarm covers exactly seconds 0 through 6. The first receiving opportunity is 08:00:07. |
| [36-line-holiday](../examples/36-line-holiday/input.json) | [JSON](../expected/36-line-holiday.json) | The line is off until 08:15 and its own shift is closed thereafter. Line availability is zero. The plant still receives at 08:00. |
| [37-resource-overnight](../examples/37-resource-overnight/input.json) | [JSON](../expected/37-resource-overnight.json) | The operator’s Saturday 01:15–03:00 overlaps Friday’s overnight plant shift for 105 minutes. The plant’s Saturday closure leaves its Friday start intact. |
| [38-closed-destination](../examples/38-closed-destination/input.json) | [JSON](../expected/38-closed-destination.json) | The Chicago arrival is Tuesday 07:30. Zero extra search dates excludes Wednesday’s first shift. |
| [39-touching-shifts](../examples/39-touching-shifts/input.json) | [JSON](../expected/39-touching-shifts.json) | 08:55–09:00 and 09:00–09:15 touch, so a continuous 1,200 seconds fits. The 09:05 receiving cutoff creates no work gap. |
| [40-reversed-labels](../examples/40-reversed-labels/input.json) | [JSON](../expected/40-reversed-labels.json) | 01:55−04:00 to 01:05−05:00 looks reversed on the clock. 05:55–06:05 UTC is ten minutes forward. |
| [41-overnight-cutoff](../examples/41-overnight-cutoff/input.json) | [JSON](../expected/41-overnight-cutoff.json) | Friday’s 23:30 cutoff also governs the Saturday tail. The same 300 staffed minutes remain, but the next admissible shift starts the following Friday at 22:00. |
| [42-corrected-twice](../examples/42-corrected-twice/input.json) | [JSON](../expected/42-corrected-twice.json) | Two recordings share an effective date. At January 22 18:00 UTC the newer recording restores Tuesday’s 08:00 opening, regardless of array order. |
| [43-one-minute-cutoff-edit](../examples/43-one-minute-cutoff-edit/input.json) | [JSON](../expected/43-one-minute-cutoff-edit.json) | Only the cutoff from case 02 moves, to 15:01. The same 15:00 arrival is now eligible immediately. All 60 minutes still count. |
| [44-earlier-receipt](../examples/44-earlier-receipt/input.json) | [JSON](../expected/44-earlier-receipt.json) | At 00:09:59 on spring Sunday the first shift opens in one second. A later 02:30 boundary does not exist, but it cannot affect that wait. A later request needing that shift must fail clearly. |
| [45-historical-offset](../examples/45-historical-offset/input.json) | [JSON](../expected/45-historical-offset.json) | Monrovia used an offset of −00:44:30 on January 1, 1971 in both tested rule sets. Arrival 07:59:58 and opening 08:00 correspond to 08:44:28 and 08:44:30 UTC. The wait is two seconds and the full offset must round-trip. |

## Additional checks outside the packet table

- [Scope at the time boundary](../tests/test_resolution_scope.py) rejects 24:00 before
  it can change the business date. It checks a midnight shift end that occurs twice
  and structural errors on requests that also contain unresolved observations.
- [Amendment cases](../tests/test_amendments.py) show one Monday change with a
  held-out neighbor, overnight replacement, two overlapping outages, historical
  revisions, and a one-hour line window moved forward by one hour. The last case
  loses the original slot despite identical minute totals.

- [Consumer decisions](../tests/test_decision_handoff.py) cover recorded releases,
  two independent sites and a Wednesday cutoff with a piece still missing Friday.
- [Scope](../tests/test_scope.py) checks an overnight revision handoff, absence of future
  evidence and a nonexistent Sunday boundary next to a valid Monday.
- [Minute and second precision](../tests/test_precision.py) rejects a lossy wire result.
  [Receipt search](../tests/test_rules.py) checks a three-day search failing where four succeed.
- [Differential checks](../tests/test_differential.py) independently enumerate UTC minutes
  in 128 windows and sets of seconds in 30 overlapping outage combinations. Reuse the fixed
  seeds in that file to reproduce a failure.
- [Havana](../demo/havana/input.json) has the same local labels and policy under two rule
  releases. The former autumn repeat adds an hour to 23:30–02:30, changing three staffed
  hours to four. See [replay checks](verification.md) for the two-provider test.
