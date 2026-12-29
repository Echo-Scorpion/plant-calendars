"""Buyer-owned contract and clearance rules. The calendar only supplies time."""

from datetime import date

from plant_calendars import PlantCalendar, instant_utc


def visible_receipt(data: dict, as_of):
    event = data.get("receipt_event")
    if event is not None and instant_utc(event["recorded_at"], "recorded_at") <= as_of:
        return event
    return None


def assess(calendar: PlantCalendar, data: dict) -> dict:
    """A single delivery with independent, quantity-specific quality releases."""
    arrived = calendar.instant(data["start"])
    as_of = calendar.as_of
    if as_of is None or arrived > as_of:
        raise ValueError("A recorded arrival and observation time are required")
    required, delivered = data["required"], data["arrived"]
    if any(type(n) is not int or n <= 0 for n in (required, delivered)):
        raise ValueError("Quantities must be positive integer pieces")
    appointment = calendar.next_receiving(arrived, resources=["dock"])
    receipt = visible_receipt(data, as_of)
    received, accepted_at = 0, None
    if receipt is not None:
        received = receipt["quantity"]
        accepted_at = calendar.instant(receipt["effective_at"])
        if type(received) is not int or not 0 < received <= delivered:
            raise ValueError("Recorded receipt quantity must be within the delivery")
        if not arrived <= accepted_at <= instant_utc(receipt["recorded_at"], "recorded_at"):
            raise ValueError("A receipt must follow arrival and precede its recording")
    observed = []
    for release in data["releases"]:
        recorded = instant_utc(release["recorded_at"], "recorded_at")
        if recorded > as_of:
            continue
        effective = calendar.instant(release["effective_at"])
        quantity = release["quantity"]
        if not arrived <= effective <= recorded:
            raise ValueError("A clearance must follow arrival and precede its recording")
        if accepted_at is not None and effective < accepted_at:
            raise ValueError("A clearance cannot precede the physical receipt")
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Expected a positive clearance quantity")
        observed.append((effective, quantity))
    cleared, threshold = 0, None
    for effective, quantity in sorted(observed):
        cleared += quantity
        if cleared > delivered:
            raise ValueError("Cleared quantity exceeds delivery")
        if receipt is not None and cleared > received:
            raise ValueError("Cleared quantity exceeds recorded receipt")
        if received >= required and cleared >= required and threshold is None:
            threshold = calendar.rules.local(effective)
    arrival_day = arrived.astimezone(calendar.rules.tz).date()
    return {
        "arrived_on_time": arrival_day <= date.fromisoformat(data["due_date"]),
        "receipt": appointment.local_time,
        "received": received,
        "received_at": calendar.rules.local(accepted_at) if accepted_at is not None else None,
        "cleared": cleared,
        "short": max(required - min(cleared, received), 0),
        "release_for_required_quantity": threshold,
    }


def forecast_error(calendar: PlantCalendar, predicted: str, actual: str) -> dict:
    """Separate the timestamp error from its downstream scheduling consequence."""
    a, b = calendar.instant(predicted), calendar.instant(actual)
    early, late = [calendar.next_receiving(t, resources=["dock"]) for t in (a, b)]
    return {
        "arrival_error_seconds": int((b - a).total_seconds()),
        "receipt_error_seconds": int((late.instant - early.instant).total_seconds()),
        "receiving_day_changed": early.owner != late.owner,
        "false_immediate_receipt": early.wait_seconds == 0 and late.wait_seconds > 0,
    }
