from sqlalchemy import Connection, text


_CHARGE_GROUPS = text("""
    SELECT GROUPING(institution, route, care) AS grouping_mask,
           institution, route, care,
           sum(crate_count)::bigint AS crates, sum(package_count)::bigint AS packages,
           sum(invoice_count)::bigint AS invoices,
           sum(expected_cents)::bigint AS expected_cents,
           sum(billed_cents)::bigint AS billed_cents
    FROM audit_charge_rows
    GROUP BY GROUPING SETS (
        (institution, route, care), (institution, route), (institution, care), (institution), ()
    )
    ORDER BY grouping_mask, institution COLLATE "C" NULLS LAST,
             route COLLATE "C" NULLS LAST, care COLLATE "C" NULLS LAST
""")


def query_charge_groups(connection: Connection) -> list[dict]:
    return [dict(row) for row in connection.execute(_CHARGE_GROUPS).mappings()]
