"""Build the self-contained Lake decision review from verified local caller records.

Run from the project root with python -m report.render. The report is a separate
example artifact. The production package has no browser dependency.
"""

import base64
from collections import Counter
from datetime import datetime
from html import escape
import json
from pathlib import Path
from string import Template

from demo.scenario import freeze, load, reopen
from plant_calendars import instant_utc, verify_record

HERE = Path(__file__).resolve().parent
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
NAMES = ("Planning cutoff", "Clearance recorded", "Calendar corrected")
DATES = ("2026-01-20T09:00-05:00", "2026-01-20T09:05-05:00", "2026-01-21T12:00Z")


def local(text):
    point = datetime.fromisoformat(text)
    return f"{DAYS[point.weekday()]} {point:%H:%M}" + (
        f":{point.second:02}" if point.second else ""
    )


def compact(rows):
    """Combine only adjacent intervals having the same operational meaning."""
    spans = []
    for row in rows:
        reasons = row["exclusions"]
        if len(reasons) > 1:
            raise ValueError("This handoff illustration expects one exclusion at a time")
        kind = reasons[0].split()[0] if reasons else "eligible"
        if kind == "eligible" and row["past_cutoff"]:
            kind = "cutoff"
        if spans and spans[-1][0] == kind and spans[-1][2] == row["start"]:
            spans[-1][2] = row["end"]
            spans[-1][3] += row["seconds"]
        else:
            spans.append([kind, row["start"], row["end"], row["seconds"]])
    return spans


def strip(spans, mode):
    colors = {
        "off_shift": "off",
        "closed_date": "closed",
        "eligible": "eligible",
        "cutoff": "eligible",
        "maintenance": "maint" if mode == "work" else "eligible",
    }
    pieces = []
    for kind, _, _, seconds in spans:
        if mode == "work" and kind in ("off_shift", "closed_date"):
            continue
        pieces.append(f'<i class="{colors[kind]}" style="flex-grow:{seconds}"></i>')
    return "".join(pieces)


def render_one(index, observed, panel):
    data = load()
    data["as_of"] = observed
    record = freeze(data)
    result = reopen(record)
    line = record["calendar_record"]
    verified = verify_record(line)
    (plant,) = verified.calendars
    spans = compact(verified.trace["staffing"])
    current = plant.rules.local(instant_utc(observed, "as_of"))
    buyer = result["purchasing"]
    timer = result["timer"]
    totals = Counter()
    table = []
    labels = {
        "eligible": "Staffed · line available",
        "cutoff": "Staffed · past receiving cutoff",
        "off_shift": "Off shift",
        "closed_date": "Shift cancelled · holiday",
        "maintenance": "Line maintenance · guard check",
    }
    for kind, start, end, seconds in spans:
        if seconds % 60:
            raise ValueError("The Lake timeline displays whole minutes")
        minutes = seconds // 60
        totals[kind] += minutes
        table.append(
            f"<tr><td>{local(start)}</td><td>{local(end)}</td>"
            f"<td>{minutes:,}</td><td>{labels[kind]}</td></tr>"
        )
    elapsed = sum(totals.values())
    machine = totals["eligible"] + totals["cutoff"]
    staffed = machine + totals["maintenance"]
    if (
        elapsed != verified.result["elapsed_minutes"]
        or machine != verified.result["staffed_minutes"]
        or machine * 60 != timer["machine_seconds"]
        or staffed * 60 != timer["staffed_seconds"]
    ):
        raise ValueError("Timeline does not reconcile with the two callers")
    required, cleared = data["required"], buyer["cleared"]
    pieces = "".join(
        '<i class="cleared"></i>'
        if n <= cleared
        else '<i class="missing"></i>'
        if n <= required
        else "<i></i>"
        for n in range(1, data["arrived"] + 1)
    )
    ready = result["confirmed_line_ready"]
    status = (
        f"{buyer['short']} pieces short"
        if ready is None
        else f"Eligible at {local(ready).split()[1]}"
    )
    notes = (
        "Hold the start. The line is available, but only six of the eight required pieces have clearance.",
        "Four more pieces cleared at 08:50. The record arrived at 09:05, after the planning cutoff.",
        "Reopening Monday moves the forecast. The dock still received the parts on Tuesday.",
    )

    def encoded(value):
        text = json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
        return base64.b64encode(text.encode()).decode("ascii")

    values = dict(
        key=index,
        stage=NAMES[index],
        stageTime=local(current),
        state="hold" if ready is None else "ready",
        status=status,
        reason=notes[index],
        elapsed=f"{elapsed:,}",
        staffed=staffed,
        machine=machine,
        clock=strip(spans, "clock"),
        work=strip(spans, "work"),
        closed=totals["closed_date"],
        off=f"{totals['off_shift']:,}",
        maintenance=totals["maintenance"],
        rows="".join(table),
        required=required,
        cleared=cleared,
        pieces=pieces,
        delivered=data["arrived"],
        received=buyer["received"],
        receipt=local(buyer["receipt"]),
        actual=local(buyer["received_at"]),
        inspection=local(result["inspection_estimate"]),
        possible=local(result["conditional_line_ready"]),
        confirmed=local(ready) if ready else "Pending clearance",
        kit=timer["eligible_wait_seconds"],
        lineid=escape(line["id"]),
        engine=escape(line["engine"]),
        handoffid=escape(record["id"]),
        zone=escape(result["zone_release"]),
        evidence=encoded(line),
        handoff=encoded(record),
        visibility=" hidden" if index else "",
    )
    return panel.substitute(values), local(current)


def build():
    html = Template((HERE / "page.template").read_text(encoding="utf8"))
    panel = Template((HERE / "decision.template").read_text(encoding="utf8"))
    tabs, pages = [], []
    for index, (name, stamp) in enumerate(zip(NAMES, DATES, strict=True)):
        content, when = render_one(index, stamp, panel)
        checked = " checked" if index == 0 else ""
        tabs.append(
            f'<label><input type="radio" name="view" value="{index}"{checked} '
            f'aria-controls="state-{index}"><span><b>{name}</b><small>{when}</small>'
            f"</span></label>"
        )
        pages.append(content)
    return html.substitute(tabs="".join(tabs), pages="".join(pages))


if __name__ == "__main__":
    target = HERE / "index.html"
    target.write_text(build(), encoding="utf8", newline="\n")
    print("Wrote report/index.html from three verified decisions.")
