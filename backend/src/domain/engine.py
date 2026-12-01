from sqlalchemy import Connection

from .charges import install_charge_inputs, install_charge_rows
from .groups import query_charge_groups
from .inputs import Payload
from .reconciliation import reconcile
from src.repositories.bookings import plan_and_book


def compute(connection: Connection, payload: Payload, input_id: str, run_id: str) -> dict:
    """Compute one batch inside the caller's transaction.

    The caller is expected to hold the batch lock so that confirming allocations
    and issuing the difference sheets cannot interleave with another run.
    """
    install_charge_inputs(connection, payload)
    booked_lines, held_bills = plan_and_book(connection, payload, input_id, run_id)
    install_charge_rows(connection, input_id)
    groups = query_charge_groups(connection)
    return reconcile(groups, held_bills, booked_lines)
