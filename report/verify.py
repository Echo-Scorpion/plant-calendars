"""Check the actual self-contained report and its downloads against the handoff brief."""

import base64
import json
from html.parser import HTMLParser

from demo.scenario import reopen
from plant_calendars import verify_record

from .render import HERE, build


class Attachments(HTMLParser):
    def __init__(self):
        super().__init__()
        self.records = {}

    def handle_starttag(self, tag, attrs):
        props = dict(attrs)
        if tag == "a":
            name, data = props["download"], props["href"]
            prefix = "data:application/json;base64,"
            if name in self.records or not data.startswith(prefix):
                raise ValueError("Expected unique local JSON attachments")
            self.records[name] = json.loads(base64.b64decode(data[len(prefix) :], validate=True))
        if "src" in props:
            raise ValueError("Report must be self-contained")


def check(page):
    files = Attachments()
    files.feed(page)
    files.close()
    records = files.records
    for n in range(3):
        line = records.pop(f"lake-{n}.json")
        complete = records.pop(f"lake-{n}-handoff.json")
        if line["id"] != complete["calendar_record"]["id"]:
            raise ValueError(f"Mismatched line evidence for view {n}")
        answer = verify_record(line).result
        callers = reopen(complete)
        timer, buyer = callers["timer"], callers["purchasing"]
        staffed = 30 + 60 + (480 if n == 2 else 0)
        expected = (
            5370,
            staffed - 15,
            staffed * 60,
            (staffed - 15) * 60,
            4,
            10 if n else 6,
            0 if n else 2,
            "2026-01-19T08:00-05:00" if n == 2 else "2026-01-20T08:00-05:00",
            "2026-01-20T08:00-05:00",
            "2026-01-20T08:45:02-05:00",
            "2026-01-20T08:50-05:00" if n else None,
        )
        observed = (
            answer["elapsed_minutes"],
            answer["staffed_minutes"],
            timer["staffed_seconds"],
            timer["machine_seconds"],
            timer["eligible_wait_seconds"],
            buyer["cleared"],
            buyer["short"],
            buyer["receipt"],
            buyer["received_at"],
            callers["conditional_line_ready"],
            callers["confirmed_line_ready"],
        )
        if expected != observed:
            raise ValueError(f"Unexpected view {n} result: {observed}")
        print(f"View {n}  |  {staffed}/{staffed - 15} minutes  |  {buyer['short']} short")
    if records:
        raise ValueError("Unexpected downloads in the report")


if __name__ == "__main__":
    page = (HERE / "index.html").read_text(encoding="utf8")
    check(page)
    if build() != page:
        raise ValueError("Report differs from the current provider, callers or templates")
    print("All six downloads verified. Report matches the current inputs.")
