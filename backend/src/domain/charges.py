from sqlalchemy import Connection, text

from .inputs import Payload


CARE_RATES = {"dry": 0, "humidity": 250, "shock": 400}


def install_charge_inputs(connection: Connection, payload: Payload) -> None:
    connection.execute(text("""
        CREATE TEMP TABLE audit_packages (
            package_id text PRIMARY KEY, institution text NOT NULL, route text NOT NULL, care text,
            crates integer NOT NULL, base_cents_per_crate integer NOT NULL,
            controlled_minutes integer NOT NULL
        ) ON COMMIT DROP
    """))
    connection.execute(text("""
        CREATE TEMP TABLE audit_lines (
            line_id text PRIMARY KEY, route text NOT NULL, care text, billed_cents bigint NOT NULL
        ) ON COMMIT DROP
    """))
    connection.execute(text("""
        CREATE TEMP TABLE audit_care_rates (
            care text PRIMARY KEY, cents_per_period integer NOT NULL
        ) ON COMMIT DROP
    """))
    connection.execute(text("""
        CREATE TEMP TABLE audit_charge_rows (
            institution text NOT NULL, route text NOT NULL, care text,
            crate_count bigint NOT NULL, package_count bigint NOT NULL, invoice_count bigint NOT NULL,
            expected_cents bigint NOT NULL, billed_cents bigint NOT NULL
        ) ON COMMIT DROP
    """))
    connection.execute(
        text("INSERT INTO audit_care_rates VALUES (:care, :cents)"),
        [{"care": care, "cents": cents} for care, cents in CARE_RATES.items()],
    )
    if payload.packages:
        connection.execute(text("""
            INSERT INTO audit_packages VALUES
            (:package_id, :institution, :route, :care, :crates, :base_cents_per_crate, :controlled_minutes)
        """), [package.model_dump() for package in payload.packages])
    if payload.invoice_lines:
        connection.execute(text("""
            INSERT INTO audit_lines VALUES (:line_id, :route, :care, :billed_cents)
        """), [line.model_dump(include={"line_id", "route", "care", "billed_cents"}) for line in payload.invoice_lines])


def install_charge_rows(connection: Connection, input_id: str) -> None:
    """Combine crate manifest charges with the shares already booked for this batch.

    Only shares committed to the booking ledger are counted as billed. Held bills
    (no allocation, mismatched allocation or a booking still in flight) contribute
    nothing, so the remaining bills reconcile as usual.
    """
    connection.execute(text("""
        INSERT INTO audit_charge_rows
        SELECT p.institution, p.route, p.care, p.crates, 1, 0,
               p.crates * (p.base_cents_per_crate
                 + ((p.controlled_minutes + 29) / 30) * coalesce(r.cents_per_period, 0)),
               0
        FROM audit_packages p
        LEFT JOIN audit_care_rates r USING (care)
    """))
    connection.execute(text("""
        INSERT INTO audit_charge_rows
        SELECT b.institution, l.route, l.care, 0, 0, 1, 0, b.cents
        FROM bookings b
        JOIN audit_lines l USING (line_id)
        WHERE b.input_id = :input_id
    """), {"input_id": input_id})
