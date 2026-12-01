from sqlalchemy import Connection, select, text

from src.encoding import now_ms
from src.models import bookings

from src.domain.inputs import CarrierLine, Payload


def existing_bookings(connection: Connection, input_id: str) -> dict[str, list[dict]]:
    rows = connection.execute(
        select(bookings).where(bookings.c.input_id == input_id)
        .order_by(bookings.c.line_id, bookings.c.institution)
    ).mappings()
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["line_id"], []).append(dict(row))
    return grouped


def lock_batch(connection: Connection, input_id: str) -> None:
    """Serialise allocation confirmation for one batch for the transaction."""
    connection.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"batch:{input_id}"})


def _line_summary(line: CarrierLine, shares: list[dict]) -> dict:
    return {
        "line_id": line.line_id,
        "route": line.route,
        "care": line.care,
        "billed_cents": line.billed_cents,
        "allocations": [
            {"institution": share["institution"], "cents": share["cents"]} for share in shares
        ],
    }


def _held(line: CarrierLine, reason: str, shares: list[dict] | None = None) -> dict:
    known = shares or [
        {"institution": allocation.institution, "cents": allocation.cents}
        for allocation in line.allocations
    ]
    return {
        "line_id": line.line_id,
        "route": line.route,
        "care": line.care,
        "billed_cents": line.billed_cents,
        "allocated_cents": sum(share["cents"] for share in known),
        "allocations": known,
        "reason": reason,
    }


def plan_and_book(
    connection: Connection, payload: Payload, input_id: str, run_id: str,
) -> tuple[list[dict], list[dict]]:
    """Book whole carrier bills, never single institution shares.

    A bill is booked only when its institution shares add up to the billed amount.
    Every share of one bill is inserted in this same transaction, so concurrent
    confirmations either book the entire bill or leave the entire bill for the
    next run. Bills that are not split or do not add up are reported as held.
    """
    existing = existing_bookings(connection, input_id)
    booked_lines: list[dict] = []
    held_bills: list[dict] = []

    for line in payload.invoice_lines:
        shares = existing.get(line.line_id)
        if shares:
            requested = {allocation.institution: allocation.cents for allocation in line.allocations}
            committed = {share["institution"]: share["cents"] for share in shares}
            if requested == committed and line.allocated_cents == line.billed_cents:
                booked_lines.append(_line_summary(line, shares))
            else:
                # A different split is already on the ledger (or still in flight);
                # do not touch it, leave the whole bill for the next confirmation.
                held_bills.append(_held(line, "in_flight", shares))
            continue

        if not line.allocations:
            held_bills.append(_held(line, "unallocated"))
            continue
        if line.allocated_cents != line.billed_cents:
            held_bills.append(_held(line, "allocation_mismatch"))
            continue

        connection.execute(
            bookings.insert(),
            [
                {
                    "input_id": input_id, "line_id": line.line_id,
                    "institution": allocation.institution, "cents": allocation.cents,
                    "run_id": run_id, "created_at_ms": now_ms(),
                }
                for allocation in line.allocations
            ],
        )
        booked_lines.append(_line_summary(line, [
            {"institution": allocation.institution, "cents": allocation.cents}
            for allocation in line.allocations
        ]))

    return booked_lines, held_bills
