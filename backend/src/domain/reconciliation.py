from collections import Counter


_LEVELS = {
    # GROUPING(institution, route, care): care is bit 0, route bit 1, institution bit 2.
    0: "detail",             # institution, route, care
    1: "institution_route",  # care grouped away
    2: "institution_care",   # route grouped away
    3: "institution_total",  # only institution
    7: "batch_total",        # nothing grouped by
}


def _issues(group: dict) -> list[str]:
    issues = []
    if group["care"] is None:
        issues.append("unclassified")
    if not group["invoices"]:
        issues.append("missing_invoice")
    if not group["packages"]:
        issues.append("missing_package")
    if group["difference_cents"] > 0:
        issues.append("billed_high")
    elif group["difference_cents"] < 0:
        issues.append("billed_low")
    return issues


def _institution_sheet(institution: str, items: list[dict]) -> dict:
    detail = [group for group in items if group["level"] == "detail"]
    for group in detail:
        group["issues"] = _issues(group)
        group["ready_for_close"] = not group["issues"]

    total = next(group for group in items if group["level"] == "institution_total")
    counts = Counter()
    for group in detail:
        counts.update(group["issues"])

    return {
        "institution": institution,
        "detail": detail,
        "route_subtotals": [group for group in items if group["level"] == "institution_route"],
        "care_subtotals": [group for group in items if group["level"] == "institution_care"],
        "total": total,
        "expected_cents": total["expected_cents"],
        "billed_cents": total["billed_cents"],
        "difference_cents": total["difference_cents"],
        "issue_counts": dict(counts),
        "groups_to_review": sum(not group["ready_for_close"] for group in detail),
        "ready_for_close": all(group["ready_for_close"] for group in detail),
    }


def reconcile(groups: list[dict], held_bills: list[dict] | None = None,
              booked_lines: list[dict] | None = None) -> dict:
    """Turn the grouping-set rows into one difference sheet per institution.

    Each institution only ever sees its own detail rows and its own route and
    care subtotals; the batch view is the union of those sheets plus the bills
    that could not be booked and therefore stay on hold.
    """
    held_bills = held_bills or []
    booked_lines = booked_lines or []

    for group in groups:
        group["level"] = _LEVELS[group["grouping_mask"]]
        group["difference_cents"] = group["billed_cents"] - group["expected_cents"]

    by_institution: dict[str, list[dict]] = {}
    grand = None
    for group in groups:
        if group["level"] == "batch_total":
            grand = group
        else:
            by_institution.setdefault(group["institution"], []).append(group)

    sheets = [
        _institution_sheet(institution, items)
        for institution, items in sorted(by_institution.items())
    ]

    issue_counts = Counter()
    for sheet in sheets:
        issue_counts.update(sheet["issue_counts"])

    if grand is None:
        expected_cents = billed_cents = 0
    else:
        expected_cents = grand["expected_cents"]
        billed_cents = grand["billed_cents"]

    batch = {
        "institutions": len(sheets),
        "expected_cents": expected_cents,
        "billed_cents": billed_cents,
        "difference_cents": billed_cents - expected_cents,
        "issue_counts": dict(issue_counts),
        "groups_to_review": sum(sheet["groups_to_review"] for sheet in sheets),
        "held_bills": len(held_bills),
        "ready_for_close": all(sheet["ready_for_close"] for sheet in sheets) and not held_bills,
    }
    return {
        "scope": "batch",
        "institutions": sheets,
        "batch": batch,
        "held_bills": held_bills,
        "booked_lines": booked_lines,
    }
