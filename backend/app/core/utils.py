from datetime import datetime, timezone
from uuid import uuid4


def now() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> str:
    return str(uuid4())