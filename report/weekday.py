"""Review one weekday of an existing resource with its current exceptions."""

from .impact import review


def review_weekday(calendar, plan, resource, weekday, shifts):
    """Replace all shifts on one weekday for comparison only.

    Build the resource definition from this call's base so that even closures
    outside the review plan survive. The normal amendment rules validate it.
    Include a normal occurrence of this weekday in the plan. Check the
    proposed staffing trace separately from the protected neighbors.
    """
    if not isinstance(calendar, dict) or not isinstance(calendar.get("resources", {}), dict):
        raise ValueError("Expected a plant calendar with named resources")
    if calendar.get("revisions"):
        raise ValueError("Use a dated amendment to change a revised calendar")
    resources = calendar.get("resources", {})
    if not isinstance(resource, str) or resource not in resources:
        raise ValueError(f"Unknown resource: {resource!r}")
    original = resources[resource]
    if original == {}:
        raise ValueError(f"{resource} inherits plant hours. Supply a complete resource definition.")
    if not isinstance(original, dict) or not isinstance(original.get("weekly"), dict):
        raise ValueError(f"Expected a weekly schedule for {resource}")
    if not isinstance(weekday, str):
        raise ValueError("Expected a weekday such as tue")
    proposed = {**original, "weekly": {**original["weekly"], weekday: shifts}}
    report = review(calendar, plan, {"resources": {resource: proposed}})
    if not any(resource in window.get("resources", ()) for window in plan["windows"].values()):
        raise ValueError(f"Include a staffing window for {resource} in the plan")
    return report
