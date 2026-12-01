import json
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select

from src.config import DEMO_PASSWORD, PROJECT
from src.constants import Role
from src.database import engine
from src.domain.fixtures import SAMPLE
from src.domain.inputs import Payload
from src.encoding import checksum, now_ms
from src.models import inputs, users
from src.repositories.seed import insert_if_missing
from src.security.passwords import hash_password


DEMO_USERS = (
    {"email": "admin@demo.local", "role": Role.ADMIN, "institution": None},
    {"email": "finance@demo.local", "role": Role.FINANCE, "institution": None},
    {"email": "operator@demo.local", "role": Role.OPERATOR, "institution": None},
    {"email": "viewer@demo.local", "role": Role.VIEWER, "institution": None},
    {"email": "nmc@demo.local", "role": Role.VIEWER, "institution": "NMC"},
    {"email": "pmu@demo.local", "role": Role.VIEWER, "institution": "PMU"},
)


def seed() -> dict:
    parsed = Payload.model_validate(SAMPLE).model_dump(mode="json")
    with engine.begin() as connection:
        for demo in DEMO_USERS:
            if connection.execute(select(users.c.email).where(users.c.email == demo["email"])).first() is None:
                insert_if_missing(connection, users, {
                    **demo, "can_audit": True, "password_hash": hash_password(DEMO_PASSWORD),
                }, "email")
        demo_id = str(uuid5(NAMESPACE_URL, f"{PROJECT}/demo"))
        insert_if_missing(connection, inputs, {
            "id": demo_id, "label": "交班样本", "owner": "admin@demo.local",
            "checksum": checksum(parsed), "payload": parsed, "is_demo": True, "created_at_ms": now_ms(),
        }, "id")
        return {
            "users": connection.scalar(select(func.count()).select_from(users)),
            "batches": connection.scalar(select(func.count()).select_from(inputs)),
            "sample_id": demo_id,
        }


if __name__ == "__main__":
    print(json.dumps(seed(), ensure_ascii=False))
