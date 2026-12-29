"""A self-contained, fictional two-plant acceptance check using only the public API."""

from plant_calendars import PlantCalendar, capture, replay, verify_record

ORIGIN = {
    "plant": "Lake",
    "zone": "America/New_York",
    "version": "night",
    "weekly": {"sat": [["22:00", "04:00"]]},
}
DESTINATION = {
    "plant": "River",
    "zone": "America/Chicago",
    "version": "night",
    "weekly": {"sat": [["22:00", "04:00"]]},
    "closed_dates": ["2026-11-01"],
    "resources": {"dock": {"weekly": {"sat": [["23:30", "03:00"]]}}},
    "outages": [
        {
            "kind": "maintenance",
            "resource": "dock",
            "reason": "Scanner reset",
            "start": "2026-11-01T01:29:58-05:00",
            "end": "2026-11-01T01:30:03-05:00",
        },
        {
            "kind": "emergency",
            "reason": "Power interruption",
            "start": "2026-11-01T01:20-05:00",
            "end": "2026-11-01T01:40-06:00",
            "recorded_at": "2026-11-01T15:00Z",
        },
    ],
}
BEFORE = "2026-11-01T14:59:59Z"
AFTER = "2026-11-01T15:00Z"


def expect(observed, wanted):
    if observed != wanted:
        raise ValueError(f"Expected {wanted!r}, received {observed!r}")


def transfer(departure, as_of):
    return capture(
        {
            "operation": "handoff",
            "calendar": ORIGIN,
            "destination": DESTINATION,
            "receiving_resources": ["dock"],
            "transit_seconds": 3600,
            "start": "2026-11-01T" + departure,
            "as_of": as_of,
        }
    )


def main():
    # Both 01:30 departures reach an 01:30 in Chicago. Each trip takes one hour.
    # Local 01:30-04 and 01:30-05 in New York are 05:30Z and 06:30Z.
    invalid = transfer("01:30", BEFORE)
    expect(replay(invalid), {"status": "invalid", "code": "ambiguous_time", "field": "start"})
    saved = []
    for known, departure, arrival, receipt, wait, finish in (
        (BEFORE, "01:30-04:00", "01:30-05:00", "01:30:03-05:00", 3, "01:00:03-06:00"),
        (BEFORE, "01:30-05:00", "01:30-06:00", "01:30-06:00", 0, "02:00-06:00"),
        (AFTER, "01:30-04:00", "01:30-05:00", "01:40-06:00", 4200, "02:10-06:00"),
        (AFTER, "01:30-05:00", "01:30-06:00", "01:40-06:00", 600, "02:10-06:00"),
    ):
        record = transfer(departure, known)
        decision = verify_record(record)
        river = decision.calendars[1]
        expected = {
            "status": "ok",
            "arrival": "2026-11-01T" + arrival,
            "first_usable": "2026-11-01T" + receipt,
            "wait_seconds": wait,
        }
        expect(decision.result, expected)
        expect(len(river.outages), 1 if known == BEFORE else 2)
        # The caller assumes immediate, uninterrupted 30-minute inspection.
        window = river.staffed_between(expected["first_usable"], "2026-11-01T04:00")
        done = window.consume(1800, resumable=False)[-1].end
        expect(river.rules.local(done), "2026-11-01T" + finish)
        print(f"{known} | {departure} -> {arrival} | wait {wait:4d} s | estimate {finish}")
        saved.append((record, expected))

    for known, plant_seconds, dock_seconds in ((BEFORE, 25200, 16195), (AFTER, 20400, 11400)):
        river = PlantCalendar.open(DESTINATION, as_of=known)
        night = ("2026-10-31T22:00", "2026-11-01T04:00")
        plant = river.staffed_between(*night)
        dock = river.staffed_between(*night, resources=["dock"])
        expect(plant.staffed_seconds, plant_seconds)
        expect(dock.staffed_seconds, dock_seconds)
        expect([d.isoformat() for d in dock.by_start_date_seconds], ["2026-10-31"])
    for record, answer in saved:
        expect(replay(record), answer)
    print("Four timed handoffs and one ambiguous departure verified. No clearance inferred.")


if __name__ == "__main__":
    main()
