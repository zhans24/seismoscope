from datetime import datetime, timezone


def as_utc(value: datetime) -> datetime:
    """Treat naive timestamps as UTC, the convention of every seismic service used here."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
