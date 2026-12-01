import logging

from src.database import engine
from src.domain.engine import compute
from src.domain.inputs import Payload
from src.encoding import canonical
from src.repositories.bookings import lock_batch
from src.repositories.runs import claim_next, finish


logger = logging.getLogger(__name__)


def execute_next() -> bool:
    claimed = claim_next()
    if claimed is None:
        return False
    run_id, claim, actor, payload, input_id = claimed
    try:
        with engine.begin() as connection:
            # One lock per batch makes "confirm allocations + issue sheets" atomic:
            # no other run can observe half-booked carrier bills.
            lock_batch(connection, input_id)
            evidence = compute(connection, Payload.model_validate(payload), input_id, run_id)
            canonical(evidence)
    except Exception:
        logger.exception("Domain calculation failed for run %s", run_id)
        finish(run_id, claim, actor, error="Business calculation failed. See worker logs.")
    else:
        if not finish(run_id, claim, actor, evidence=evidence):
            logger.warning("Ignoring result for expired claim on %s", run_id)
    return True
