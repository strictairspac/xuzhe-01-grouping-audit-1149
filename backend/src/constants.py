from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    FINANCE = "finance"
    OPERATOR = "operator"
    VIEWER = "viewer"


class Status(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Action(StrEnum):
    NEW_INPUT = "input.created"
    QUEUE = "run.queued"
    COMPLETE = "run.finished"
    USER_UPDATED = "user.updated"


WRITERS = frozenset({Role.ADMIN, Role.OPERATOR})
BATCH_READERS = frozenset({Role.ADMIN, Role.FINANCE})
LEASE_MS = 60_000
MAX_ATTEMPTS = 3
