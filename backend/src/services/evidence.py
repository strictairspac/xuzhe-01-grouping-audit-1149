from src.encoding import canonical


def scope_evidence(evidence: dict, institution: str | None) -> dict:
    """Restrict a batch result to a single institution when the caller is one.

    Finance (no institution) gets the whole batch. An institution account only
    receives its own difference sheet and the held bills that already carry one of
    its shares; batch totals, other institutions' figures and unallocated bills are
    withheld so nothing leaks across institutions.
    """
    if institution is None:
        return evidence
    sheet = next(
        (item for item in evidence.get("institutions", []) if item["institution"] == institution),
        None,
    )
    return {
        "scope": "institution",
        "institution": institution,
        "sheet": sheet,
        "held_bills": [
            bill for bill in evidence.get("held_bills", [])
            if any(share["institution"] == institution for share in bill["allocations"])
        ],
        "booked_lines": [
            line for line in evidence.get("booked_lines", [])
            if any(share["institution"] == institution for share in line["allocations"])
        ],
    }


def make_export(profile: dict, run: dict, institution: str | None = None) -> str:
    return canonical({
        "project": profile["project"], "direction": profile["direction"],
        "run_id": run["id"], "input_id": run["input_id"], "checksum": run["checksum"],
        "evidence": scope_evidence(run["evidence"], institution),
    })
