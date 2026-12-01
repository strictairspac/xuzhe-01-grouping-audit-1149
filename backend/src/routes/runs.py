from fastapi import APIRouter, Depends, HTTPException, Query, Response

from src.constants import Status
from src.repositories.batches import read_batch
from src.repositories.runs import enqueue, get_run, list_runs
from src.schemas.jobs import RunCreate
from src.security.access import Actor, actor, can_audit, can_write
from src.services.evidence import make_export, scope_evidence
from src.services.profile import describe


router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", dependencies=[Depends(actor)])
def index(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return {"items": list_runs(limit, offset), "limit": limit, "offset": offset}


@router.post("", status_code=202)
def submit(body: RunCreate, current: Actor = Depends(can_write)):
    input_id = str(body.input_id)
    if read_batch(input_id) is None:
        raise HTTPException(404, "Input batch not found")
    return enqueue(input_id, current.email)


def require_run(run_id):
    row = get_run(str(run_id))
    if row is None:
        raise HTTPException(404, "Run not found")
    return row


def require_succeeded(run: dict) -> dict:
    if run["status"] != Status.SUCCEEDED:
        raise HTTPException(409, "Evidence is available after successful execution")
    return run


@router.get("/{run_id}", dependencies=[Depends(actor)])
def detail(run_id: str):
    run = require_run(run_id)
    # Execution metadata for any authenticated reader; the difference sheets
    # themselves are only served through the access-checked endpoints below.
    return {key: value for key, value in run.items() if key not in {"evidence", "checksum"}}


@router.get("/{run_id}/evidence")
def evidence(run_id: str, current: Actor = Depends(can_audit)):
    run = require_succeeded(require_run(run_id))
    return {
        "run_id": run["id"], "input_id": run["input_id"], "status": run["status"],
        "checksum": run["checksum"],
        "scope": "batch" if current.institution is None else "institution",
        "evidence": scope_evidence(run["evidence"], current.institution),
    }


@router.get("/{run_id}/export")
def export(run_id: str, current: Actor = Depends(can_audit)):
    run = require_succeeded(require_run(run_id))
    return Response(
        make_export(describe(), run, current.institution), media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.json"'},
    )
