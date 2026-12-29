"""Verify the two example callers from one saved handoff, without live inputs."""

import argparse
from pathlib import Path

from demo.scenario import reopen
from plant_calendars.cli import read_json


def describe(record):
    result = reopen(record)
    timer, buyer = result["timer"], result["purchasing"]
    return "\n".join(
        (
            f"Verified {record['id']}",
            f"As of {result['as_of']}  |  IANA {result['zone_release']}",
            f"Dock eligible {buyer['receipt']}  |  Received {buyer['received_at']}",
            f"{timer['staffed_seconds']} staffed seconds  |  "
            f"{timer['machine_seconds']} eligible line seconds",
            f"{buyer['cleared']} cleared  |  {buyer['short']} short",
            f"Confirmed opportunity  {result['confirmed_line_ready'] or 'pending clearance'}",
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("handoff", type=Path, help="Full handoff JSON downloaded from the report")
    args = parser.parse_args()
    try:
        print(describe(read_json(args.handoff)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
