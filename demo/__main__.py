"""Run the fictional ERP handoff from the repository root."""

from .scenario import freeze, load, reopen, review, sensitivity


def main():
    data = load()
    original = freeze(data)
    for note, when in [
        ("At the planning cutoff", data["as_of"]),
        ("Clearance recorded", "2026-01-20T09:05-05:00"),
        ("Retroactive policy correction", "2026-01-21T12:00Z"),
    ]:
        result = review({**data, "as_of": when})
        buy, timer = result["purchasing"], result["timer"]
        print(f"{note}  |  {when}  |  IANA {result['zone_release']}")
        print(f"  Receipt opportunity   {buy['receipt']}")
        print(f"  Recorded receipt      {buy['received']} pieces at {buy['received_at']}")
        print(f"  Inspection estimate   {result['inspection_estimate']}")
        print(
            f"  Required / cleared    {data['required']} / {buy['cleared']}  ({buy['short']} short)"
        )
        print(
            f"  Staffed / line time   {timer['staffed_seconds'] // 60} / {timer['machine_seconds'] // 60} min"
        )
        print(f"  Eligible kit wait     {timer['eligible_wait_seconds']} s")
        print(f"  Conditional line time {result['conditional_line_ready']}")
        print(f"  Confirmed line time   {result['confirmed_line_ready'] or 'Pending clearance'}\n")
    result = sensitivity(data, "2026-01-20T14:59", "2026-01-20T15:00")
    print("Cutoff sensitivity")
    print(
        f"  {result['arrival_error_seconds']} s later at the gate delays the receipt opportunity "
        f"by {result['receipt_error_seconds'] // 60:,} min."
    )
    print(
        f"  Conditional line time moves from {result['predicted_ready']} to {result['revised_ready']}."
    )
    print("\nReplayed caller decisions")
    for plant, record in (("Lake", original), ("River", freeze(load("river")))):
        result = reopen(record)
        timer = result["timer"]
        print(
            f"  {plant}  |  {record['id'][:12]}  |  {result['purchasing']['receipt']}  |  "
            f"{timer['staffed_seconds'] // 60} / {timer['machine_seconds'] // 60} min  |  "
            f"{result['purchasing']['short']} short"
        )


if __name__ == "__main__":
    main()
