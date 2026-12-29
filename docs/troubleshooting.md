# Troubleshooting

Run commands from the source root unless you supply your own packet directory.
Use the same interpreter for installation and calculations.

| Symptom | What to check |
|---|---|
| `plant-calendars` is missing | Use `python -m plant_calendars`. Check `python -m pip show plant-calendars tzdata` in the active environment. Install from [the checkout](../README.md#run-the-first-calculation) if needed. |
| Unknown zone or different results on two machines | Check spelling and case against the installed IANA names. Compare `python -c "import tzdata; print(tzdata.IANA_VERSION)"` and the schedule versions. The example pins 2026f. |
| `ambiguous_time` | Add `--explain` to see both valid instants. Ask which offset the source recorded. [Two 01:30 readings](../examples/07-two-ones/input.json) can be an hour apart. |
| `nonexistent_time` or `invalid_offset` | Correct the original reading or the offset for that zone. A gap has no matching instant. A needed shift boundary inside a gap or fold requires an explicit schedule change. |
| The process succeeds but there is no time | Check JSON `status` and `code`. Modeled `invalid` and `unavailable` outcomes exit 0. A malformed packet or bad policy exits 2 with a message on stderr. |
| `search_exhausted` or `insufficient_work_time` | Check cutoffs, holidays, selected resources and the allowed horizon. Increasing `search_days` affects receiving. Extend the work window for a job that cannot fit. |
| A partial minute is rejected | Use `intervals`, `work` or `receiving` for whole seconds. See the [operation table](policy.md#json-operations). |
| A saved decision will not replay | Use a trusted original record and a compatible engine. A full demo handoff needs `python -m report.check FILE`. The CLI accepts the separate calendar record. |
| Saving fails | Choose a new name outside the input directory. Use an existing writable parent on a filesystem that supports hard links. A different record cannot replace an existing one. |

## Check a disconnected installation

Copy `examples/01-friday-holiday/` to the machine with the [offline installation](../README.md#offline-install).
From its parent directory run the following with a fresh output name.

```sh
python -I -m plant_calendars 01-friday-holiday --save offline-friday.json
python -I -m plant_calendars --replay offline-friday.json --explain
```

Both commands should return the same 90 staffed minutes. The second command
uses the stored rules and provides an interval-by-interval explanation.
